# 한판 7포커 — 공용 목소리 (GitHub Pages)

게임의 🎙️ 목소리 스튜디오가 이 폴더의 `index.json` 을 읽어 공용 목소리 목록을 보여 줍니다.
녹음 파일은 `data:audio/...` 문자열로 팩 JSON 안에 담깁니다(외부 파일 없음).

```
poker7/voices/index.json      ← 목록(이 파일)
poker7/voices/{팩id}.json     ← 목소리 팩 본문
```

## 왜 아직 비어 있나

올리기(공유)는 중계 서버가 있어야 합니다. 지금 배포된 중계 서버(`work/matgo/relay`)는
`GH_DIR=matgo/voices` 로 만들어져 있어 맞고 목소리 폴더에만 씁니다.
7포커 목소리를 올리려면 같은 중계 서버를 **`GH_DIR=poker7/voices`** 로 하나 더 배포하고,
게임 주소에 `?vrelay=<새 중계 주소>` 를 붙여 열면 됩니다(스튜디오가 그 주소로 올립니다).

- 받기(내려받기)는 중계 서버 없이도 이 `index.json` 만으로 동작합니다.
- 팩을 직접 만들어 올릴 때는 `index.json` 의 `packs` 에
  `{"id","name","author","n","url","created"}` 를 넣으면 게임 목록에 나타납니다.
