"""python -m structure_report            → 프로그램 실행
python -m structure_report build <폴더>  → 자료 폴더로 보고서(.strpt · .docx · 작성근거.csv) 만들기
python -m structure_report midas <폴더> [--model 모델.mgbx] [--no-anal] [--save] [--no-docx]
                                        → 위와 같고, Midas Gen NX API 로 해석 · 결과 값 · 그림까지 넣기
python -m structure_report init <폴더>   → 빈 자료 폴더 만들기

Midas API 키: [Midas API 설정] 에 저장한 값, 또는 환경 변수 MIDAS_MAPI_KEY · MIDAS_BASE_URL"""
import sys

a = sys.argv[1:]
if len(a) >= 2 and a[0] in ("build", "init", "midas"):
    from structure_report import folders
    if a[0] == "init":
        print(folders.create(a[1]))
    else:
        model = a[a.index("--model") + 1] if "--model" in a and a.index("--model") + 1 < len(a) else None
        folders.build(a[1], docx="--no-docx" not in a, midas=a[0] == "midas", model=model,
                      analyse="--no-anal" not in a, save_model="--save" in a)
else:
    from structure_report.app import main
    main()
