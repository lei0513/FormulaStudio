using System;
using System.Drawing;
using System.Windows.Forms;

namespace FormulaStudio.WordAddin.Ui
{
    /// <summary>
    /// 内嵌公式编辑器：像 Word 自带公式那样，输入 LaTeX 后“插入到光标处”。
    /// 只负责收集输入，真正的解析与插入由 AddinController.InsertFormula 完成。
    /// </summary>
    internal sealed class EditorForm : Form
    {
        private readonly TextBox _input;

        internal EditorForm()
        {
            Text = "插入公式";
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MinimizeBox = false;
            MaximizeBox = false;
            ShowInTaskbar = false;
            Width = 560;
            Height = 360;
            MinimumSize = new Size(440, 280);
            Font = new Font("Microsoft YaHei UI", 9F);

            var header = new Label
            {
                Text = "输入 LaTeX，插入到光标处",
                Dock = DockStyle.Top,
                Height = 40,
                Padding = new Padding(12, 10, 12, 0),
                Font = new Font("Microsoft YaHei UI", 10F, FontStyle.Bold),
            };

            _input = new TextBox
            {
                Multiline = true,
                AcceptsReturn = true,
                ScrollBars = ScrollBars.Vertical,
                WordWrap = true,
                Dock = DockStyle.Fill,
                BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Consolas", 10F),
            };

            var hint = new Label
            {
                Text = "例如 \\frac{a}{b}、x^{2}+1、\\sum_{i=1}^{n} i；可多行输入，每行插入一个公式。",
                Dock = DockStyle.Bottom,
                Height = 30,
                Padding = new Padding(12, 4, 12, 0),
                ForeColor = SystemColors.GrayText,
            };

            var buttons = new FlowLayoutPanel
            {
                Dock = DockStyle.Bottom,
                Height = 46,
                FlowDirection = FlowDirection.RightToLeft,
                Padding = new Padding(8),
            };
            buttons.Controls.Add(CreateButton("插入到光标处", delegate { InsertFormula(); }));
            buttons.Controls.Add(CreateButton("取消", delegate { DialogResult = DialogResult.Cancel; }));

            Controls.Add(_input);
            Controls.Add(hint);
            Controls.Add(buttons);
            Controls.Add(header);
        }

        internal string Latex
        {
            get { return _input == null ? string.Empty : _input.Text; }
        }

        private void InsertFormula()
        {
            if (string.IsNullOrWhiteSpace(_input.Text))
            {
                MessageBox.Show(this, "请输入 LaTeX 公式。", Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                _input.Focus();
                return;
            }
            DialogResult = DialogResult.OK;
        }

        private static Button CreateButton(string text, EventHandler onClick)
        {
            var button = new Button
            {
                Text = text,
                AutoSize = true,
                MinimumSize = new Size(96, 28),
                Margin = new Padding(6, 4, 0, 4),
            };
            button.Click += onClick;
            return button;
        }
    }
}
