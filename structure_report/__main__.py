"""python -m structure_report            → 프로그램 실행
python -m structure_report build <폴더>  → 자료 폴더로 보고서(.strpt · .docx · 작성근거.csv) 만들기
python -m structure_report init <폴더>   → 빈 자료 폴더 만들기"""
import sys

if len(sys.argv) >= 3 and sys.argv[1] in ("build", "init"):
    from structure_report import folders
    if sys.argv[1] == "init":
        print(folders.create(sys.argv[2]))
    else:
        folders.build(sys.argv[2], docx="--no-docx" not in sys.argv)
else:
    from structure_report.app import main
    main()
