using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

namespace FormulaStudio.WordAddin.Ui
{
    /// <summary>
    /// 只读文本窗口：引擎状态、环境诊断、关于都复用它，正文可以一键复制，
    /// 避免为每个信息页各写一个窗体。
    /// </summary>
    internal sealed class StatusForm : Form
    {
        private readonly IList<Tuple<string, Action>> _actions;

        internal StatusForm(string title, string heading, string body, IList<Tuple<string, Action>> actions)
        {
            _actions = actions ?? new List<Tuple<string, Action>>();
            Text = title;
            StartPosition = FormStartPosition.CenterScreen;
            MinimizeBox = false;
            ShowInTaskbar = false;
            Width = 640;
            Height = 460;
            MinimumSize = new Size(480, 320);
            Font = new Font("Microsoft YaHei UI", 9F);

            var header = new Label
            {
                Text = heading,
                Dock = DockStyle.Top,
                Height = 44,
                Padding = new Padding(12, 12, 12, 4),
                Font = new Font("Microsoft YaHei UI", 10F, FontStyle.Bold),
            };

            var content = new TextBox
            {
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Both,
                WordWrap = false,
                Dock = DockStyle.Fill,
                BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Consolas", 9F),
                Text = body ?? string.Empty,
            };

            var buttons = new FlowLayoutPanel
            {
                Dock = DockStyle.Bottom,
                Height = 46,
                FlowDirection = FlowDirection.RightToLeft,
                Padding = new Padding(8),
            };
            buttons.Controls.Add(CreateButton("关闭", delegate { Close(); }));
            buttons.Controls.Add(CreateButton("复制", delegate
            {
                try { Clipboard.SetText(content.Text); }
                catch (Exception) { MessageBox.Show(this, "剪贴板被其他程序占用，复制失败。", Text); }
            }));
            foreach (Tuple<string, Action> action in _actions)
            {
                Tuple<string, Action> captured = action;
                buttons.Controls.Add(CreateButton(captured.Item1, delegate
                {
                    try { captured.Item2(); }
                    catch (Exception ex) { MessageBox.Show(this, ex.Message, Text); }
                }));
            }

            Controls.Add(content);
            Controls.Add(buttons);
            Controls.Add(header);
        }

        private static Button CreateButton(string text, EventHandler onClick)
        {
            var button = new Button
            {
                Text = text,
                AutoSize = true,
                MinimumSize = new Size(84, 28),
                Margin = new Padding(6, 4, 0, 4),
            };
            button.Click += onClick;
            return button;
        }
    }
}
