"""Wire protocol shared by the Word add-in and the Formula Studio engine.

A frame is a four byte little-endian length followed by one UTF-8 JSON object.
The engine never parses anything but this framing on the pipe, so protocol
mistakes fail fast instead of corrupting later messages.
"""
import json
import struct

PROTOCOL_VERSION=1
MAX_FRAME=16*1024*1024
HEADER=struct.Struct('<I')

BAD_REQUEST='BAD_REQUEST'
UNKNOWN_METHOD='UNKNOWN_METHOD'
INTERNAL='INTERNAL'
ENGINE_NOT_READY='ENGINE_NOT_READY'
MODEL_MISSING='MODEL_MISSING'
OCR_FAILED='OCR_FAILED'
CONVERT_FAILED='CONVERT_FAILED'
EXPORT_FAILED='EXPORT_FAILED'
DRAFT_FAILED='DRAFT_FAILED'
SETTINGS_FAILED='SETTINGS_FAILED'
BUSY='BUSY'
CANCELED='CANCELED'

class ProtocolError(Exception):
    """A frame that cannot be decoded; the connection should be closed."""

def encode(message):
    try:
        payload=json.dumps(message,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError) as exc:
        raise ProtocolError('消息无法序列化为 JSON：'+str(exc)) from exc
    if len(payload)>MAX_FRAME:
        raise ProtocolError('消息超过 16 MB 上限：'+str(len(payload)))
    return HEADER.pack(len(payload))+payload

def decode(payload):
    try:
        message=json.loads(payload.decode('utf-8'))
    except (UnicodeDecodeError,ValueError) as exc:
        raise ProtocolError('消息不是合法的 UTF-8 JSON') from exc
    if not isinstance(message,dict):
        raise ProtocolError('消息必须是 JSON 对象')
    return message

def read_frame(read_exact):
    """Read one frame from a callable returning exactly N bytes.

    ``read_exact`` raises EOFError when the peer closed the connection.
    Returns None for a clean end of stream before a new header.
    """
    header=read_exact(4)
    if header is None:
        return None
    (length,)=HEADER.unpack(header)
    if length<=0 or length>MAX_FRAME:
        raise ProtocolError('帧长度非法：'+str(length))
    body=read_exact(length)
    if body is None:
        raise ProtocolError('连接在帧完成前断开')
    return decode(body)

def request(message_id,method,params=None):
    return {'id':message_id,'method':method,'params':params or {}}

def response(message_id,result):
    return {'id':message_id,'ok':True,'result':result}

def failure(message_id,code,message,detail=''):
    return {'id':message_id,'ok':False,'error':{'code':code,'message':message,'detail':detail}}

def notification(event,data=None):
    return {'event':event,'data':data or {}}
