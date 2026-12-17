using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace FormulaStudio.WordAddin.Engine
{
    /// <summary>
    /// 与 app/service/protocol.py 一一对应的线协议常量与帧编解码：
    /// 四字节小端长度 + UTF-8 JSON 对象，单帧上限 16 MB。
    /// </summary>
    internal static class Protocol
    {
        internal const int Version = 1;
        internal const int MaxFrame = 16 * 1024 * 1024;

        internal const string PipePrefix = @"\\.\pipe\FormulaStudio-";
        internal const string PipeSuffix = "-v1";

        internal const string BadRequest = "BAD_REQUEST";
        internal const string UnknownMethod = "UNKNOWN_METHOD";
        internal const string Internal = "INTERNAL";
        internal const string EngineNotReady = "ENGINE_NOT_READY";
        internal const string ModelMissing = "MODEL_MISSING";
        internal const string OcrFailed = "OCR_FAILED";
        internal const string ConvertFailed = "CONVERT_FAILED";
        internal const string ExportFailed = "EXPORT_FAILED";
        internal const string DraftFailed = "DRAFT_FAILED";
        internal const string SettingsFailed = "SETTINGS_FAILED";
        internal const string Busy = "BUSY";
        internal const string Canceled = "CANCELED";

        // 方案 §2.4 的超时（毫秒）。
        internal const int ConnectTimeout = 200;
        internal const int LaunchTimeout = 10000;
        internal const int HelloTimeout = 3000;
        internal const int ShortTimeout = 5000;
        internal const int ConvertTimeout = 10000;
        internal const int ExportTimeout = 15000;
        internal const int OcrTimeout = 60000;
    }

    /// <summary>引擎返回的错误响应，或加载项侧的连接/启动错误。</summary>
    internal class EngineError : Exception
    {
        internal EngineError(string code, string message, string detail = "")
            : base(message)
        {
            Code = code ?? Protocol.Internal;
            Detail = detail ?? string.Empty;
        }

        internal string Code { get; private set; }

        internal string Detail { get; private set; }

        internal string DisplayText
        {
            get
            {
                if (string.IsNullOrEmpty(Detail))
                {
                    return Message;
                }
                return Message + Environment.NewLine + Detail;
            }
        }
    }

    /// <summary>引擎不可用（未安装、启动超时、协议不匹配）：重试没有意义，直接提示用户处理。</summary>
    internal sealed class EngineNotReadyError : EngineError
    {
        internal EngineNotReadyError(string message, string detail = "")
            : base(Protocol.EngineNotReady, message, detail)
        {
        }
    }

    /// <summary>一条公式的插入载荷：LaTeX 原文、MathML 源、Office Math RTF。</summary>
    internal sealed class FormulaBlock
    {
        internal string Latex { get; set; }

        internal string MathML { get; set; }

        internal string RtfBase64 { get; set; }
    }

    internal static class Frames
    {
        private static readonly object SerializerGate = new object();
        private static readonly JavaScriptSerializer Serializer =
            new JavaScriptSerializer { MaxJsonLength = Protocol.MaxFrame, RecursionLimit = 256 };

        internal static byte[] Encode(Dictionary<string, object> message)
        {
            string json;
            lock (SerializerGate)
            {
                json = Serializer.Serialize(message);
            }
            byte[] payload = Encoding.UTF8.GetBytes(json);
            if (payload.Length > Protocol.MaxFrame)
            {
                throw new EngineError(Protocol.BadRequest, "消息超过 16 MB 上限：" + payload.Length);
            }
            byte[] frame = new byte[4 + payload.Length];
            frame[0] = (byte)(payload.Length & 0xFF);
            frame[1] = (byte)((payload.Length >> 8) & 0xFF);
            frame[2] = (byte)((payload.Length >> 16) & 0xFF);
            frame[3] = (byte)((payload.Length >> 24) & 0xFF);
            Buffer.BlockCopy(payload, 0, frame, 4, payload.Length);
            return frame;
        }

        internal static Dictionary<string, object> Decode(byte[] payload)
        {
            string json = Encoding.UTF8.GetString(payload);
            object parsed;
            lock (SerializerGate)
            {
                parsed = Serializer.DeserializeObject(json);
            }
            var message = parsed as Dictionary<string, object>;
            if (message == null)
            {
                throw new EngineError(Protocol.Internal, "引擎返回的消息不是 JSON 对象");
            }
            return message;
        }

        /// <summary>读一帧；对端正常关闭时返回 null。</summary>
        internal static byte[] Read(Stream stream)
        {
            byte[] header = ReadExact(stream, 4);
            if (header == null)
            {
                return null;
            }
            int length = header[0] | (header[1] << 8) | (header[2] << 16) | (header[3] << 24);
            if (length <= 0 || length > Protocol.MaxFrame)
            {
                throw new EngineError(Protocol.Internal, "帧长度非法：" + length);
            }
            byte[] body = ReadExact(stream, length);
            if (body == null)
            {
                throw new EndOfStreamException("连接在帧完成前断开");
            }
            return body;
        }

        internal static void Write(Stream stream, byte[] frame)
        {
            stream.Write(frame, 0, frame.Length);
            stream.Flush();
        }

        private static byte[] ReadExact(Stream stream, int size)
        {
            byte[] buffer = new byte[size];
            int offset = 0;
            while (offset < size)
            {
                int read = stream.Read(buffer, offset, size - offset);
                if (read <= 0)
                {
                    if (offset == 0)
                    {
                        return null;
                    }
                    throw new EndOfStreamException("连接在帧完成前断开");
                }
                offset += read;
            }
            return buffer;
        }
    }

    /// <summary>从 JSON 反序列化结果里安全取值。</summary>
    internal static class Json
    {
        internal static string Str(Dictionary<string, object> source, string key)
        {
            object value;
            if (source == null || !source.TryGetValue(key, out value) || value == null)
            {
                return string.Empty;
            }
            return value as string ?? value.ToString();
        }

        internal static int Int(Dictionary<string, object> source, string key, int fallback = 0)
        {
            object value;
            if (source == null || !source.TryGetValue(key, out value) || value == null)
            {
                return fallback;
            }
            try { return Convert.ToInt32(value); }
            catch (Exception) { return fallback; }
        }

        internal static bool Bool(Dictionary<string, object> source, string key, bool fallback = false)
        {
            object value;
            if (source == null || !source.TryGetValue(key, out value) || value == null)
            {
                return fallback;
            }
            if (value is bool)
            {
                return (bool)value;
            }
            bool parsed;
            return bool.TryParse(value.ToString(), out parsed) ? parsed : fallback;
        }

        internal static Dictionary<string, object> Dict(Dictionary<string, object> source, string key)
        {
            object value;
            if (source == null || !source.TryGetValue(key, out value))
            {
                return null;
            }
            return value as Dictionary<string, object>;
        }

        internal static List<object> List(Dictionary<string, object> source, string key)
        {
            object value;
            if (source == null || !source.TryGetValue(key, out value))
            {
                return new List<object>();
            }
            var list = value as List<object>;
            if (list != null)
            {
                return list;
            }
            // JavaScriptSerializer 把 JSON 数组反序列化成 object[]，而不是 List<object>。
            var array = value as object[];
            if (array != null)
            {
                return new List<object>(array);
            }
            return new List<object>();
        }

        internal static List<string> Strings(Dictionary<string, object> source, string key)
        {
            var result = new List<string>();
            foreach (object item in List(source, key))
            {
                if (item != null)
                {
                    result.Add(item.ToString());
                }
            }
            return result;
        }

        /// <summary>把诊断报告之类的嵌套对象格式化成便于阅读的缩进文本。</summary>
        internal static string Pretty(object value)
        {
            var builder = new StringBuilder();
            WritePretty(builder, value, 0);
            return builder.ToString();
        }

        private static void WritePretty(StringBuilder builder, object value, int depth)
        {
            string pad = new string(' ', depth * 2);
            var map = value as Dictionary<string, object>;
            if (map != null)
            {
                if (map.Count == 0)
                {
                    builder.AppendLine("{}");
                    return;
                }
                builder.AppendLine("{");
                foreach (KeyValuePair<string, object> pair in map)
                {
                    builder.Append(pad).Append("  ").Append(pair.Key).Append(": ");
                    WritePretty(builder, pair.Value, depth + 1);
                }
                builder.Append(pad).AppendLine("}");
                return;
            }
            var list = value as List<object>;
            if (list != null)
            {
                if (list.Count == 0)
                {
                    builder.AppendLine("[]");
                    return;
                }
                builder.AppendLine("[");
                foreach (object item in list)
                {
                    builder.Append(pad).Append("  ");
                    WritePretty(builder, item, depth + 1);
                }
                builder.Append(pad).AppendLine("]");
                return;
            }
            builder.AppendLine(value == null ? "null" : value.ToString());
        }
    }
}
