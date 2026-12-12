"""집사(Zipsa) 시작 파일.

  Zipsa.exe                         창 열기
  Zipsa.exe <압축 파일>              압축 파일 열기
  Zipsa.exe --extract-here <파일>    탐색기 메뉴: 여기에 풀기 (똑똑하게)
  Zipsa.exe --extract-exact <파일>   탐색기 메뉴: 현재 폴더에 그대로 풀기 (폴더를 만들지 않음)
  Zipsa.exe --extract-folder <파일>  탐색기 메뉴: 이름 폴더에 풀기
  Zipsa.exe --compress-zip|--compress-7z|--compress-dialog <파일…>
  Zipsa.exe --check <파일>           안심 검사 창
  Zipsa.exe x|a|l|t|check …          명령줄 (zipsa_app/cli.py)
  Zipsa.exe --selftest               자체 점검 (빌드·자동 업데이트)
  Zipsa.exe --finish-update <폴더> <pid>   자동 업데이트 마무리
  Zipsa.exe --register-shell | --unregister-shell   설치 프로그램이 부름
"""
import sys


def main() -> int:
    argv = sys.argv[1:]
    if argv[:1] == ["--selftest"]:
        from zipsa_app.selftest import run
        return run()
    if argv[:1] == ["--finish-update"] and len(argv) >= 3:
        from zipsa_app.updater import finish_update
        return finish_update(argv[1], argv[2])
    if argv[:1] in (["--register-shell"], ["--unregister-shell"]):
        from zipsa_app import i18n, shell
        from zipsa_app.common import Config
        i18n.set_lang(Config().get("lang") or None)
        (shell.register if argv[0] == "--register-shell" else shell.unregister)()
        return 0
    if argv[:1] and argv[0] in ("x", "a", "l", "t", "check"):
        from zipsa_app.cli import main as cli_main
        return cli_main(argv)
    from zipsa_app.app import run_gui
    return run_gui(argv)


if __name__ == "__main__":
    sys.exit(main())
