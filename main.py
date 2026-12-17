import logging
from logging.handlers import RotatingFileHandler
import sys
from pathlib import Path

def main():
    import os,argparse
    from app.runtime import user_data_dir
    parser=argparse.ArgumentParser();parser.add_argument('--diagnose-json');parser.add_argument('--self-test');parser.add_argument('--test-ocr',action='store_true');parser.add_argument('--test-cuda',action='store_true');parser.add_argument('--test-word',action='store_true');parser.add_argument('--engine',action='store_true');parser.add_argument('--pipe');parser.add_argument('--parent-pid',type=int);parser.add_argument('--insert-mode',action='store_true');parser.add_argument('--result');args=parser.parse_args()
    data=user_data_dir();(data/'logs').mkdir(parents=True,exist_ok=True)
    logging.basicConfig(handlers=[RotatingFileHandler(data/'logs/app.log',maxBytes=2_000_000,backupCount=3,encoding='utf-8')],level=logging.INFO)
    if args.engine:
        from app.service.engine import run_engine
        from app.service.pipe import default_pipe_name
        return run_engine(args.pipe or default_pipe_name(),args.parent_pid)
    if args.diagnose_json:
        import json
        from app.diagnostics import compatibility_report
        report=compatibility_report();target=Path(args.diagnose_json);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if report['editor_ready'] else 1
    if args.self_test:
        from app.selftest import run
        return run(args.self_test,args.test_ocr,args.test_word,args.test_cuda)
    from PySide6.QtWidgets import QApplication,QMessageBox
    from app.ui.main import MainWindow
    app=QApplication(sys.argv)
    def handle(exc_type,value,tb):
        logging.error('Unhandled exception',exc_info=(exc_type,value,tb));QMessageBox.warning(None,'程序错误',str(value))
    sys.excepthook=handle
    window=MainWindow(insert_mode=args.insert_mode,insert_result=args.result);window.show();return app.exec()

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
