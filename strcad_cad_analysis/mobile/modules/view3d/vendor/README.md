# vendor — 인터넷 없이 쓰는 라이브러리

| 파일 | 무엇 | 판 | 라이선스 |
|---|---|---|---|
| `three.min.js` | three.js (3D 그리기) — ES 모듈 한 파일 | 0.187.0 | MIT (`LICENSE-three.txt`) |

만든 방법 (판을 올릴 때만, 앱에는 빌드 도구 없음):
```bash
npm pack three@0.187.0 && tar xzf three-0.187.0.tgz
npx esbuild package/build/three.module.js --bundle --minify --format=esm --legal-comments=inline --outfile=three.min.js
```
(0.187 은 `three.module.js` 가 `three.core.js` 를 불러오므로 한 파일로 묶음)
