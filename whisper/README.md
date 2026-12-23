# 🎧 이어폰 AI 비서 (whisper) — v1.4.5 (웹 v4.5 · 앱 1.4.5)

> **v1.4.5 (2026-12-24) — 🔊 스피커 모드 바지인 수정 · 🔑 말속 키워드 명령**
> - 정석호 님 실기기 제보(“스피커모드에서는 전혀 말이 안먹힘”) + 추가 지시(“말중에 단어를 캐치해서 필요한건 적용 … 플레이종료해줘에서 종료가 들어있으면 반응, 다음곡, 다음 등”). `versionCode 35 · versionName 1.4.5` · 웹 v4.5 / 앱 1.4.5 · `APP_VERSION_FALLBACK { code: 35, name: '1.4.5' }` · `지금 버전 v1.4.5 · 빌드 35`.
> - **원인** — 스피커 모드에서도 리스너는 켜져 있었지만 ① 고정 하한(스피커 950 · AEC 650)과 `noiseFloor × 3.5` 가 실제 스피커 잔여 반향(200~500) 대비 보통 음량 발화(30~60cm, 밴드 RMS 400~600)를 전혀 넘지 못했다 → 적응형 SNR(소음 바닥 × 1.55(AEC)/1.9(비AEC)) + 하한(170/260) + 160ms 시작 보정. ② `BargeInListener` 읽기 실패·디지털 무음 시 `running=true` 좀비 버그 수정(반드시 stop·소스 내려가기 VOICE_COMMUNICATION→VOICE_RECOGNITION→MIC·녹음 상태 확인·재시도) · `pauseForBargeIn` 메인 스레드 즉시 취소.
> - **발화 감지(VAD)** — 이어폰 240ms · 스피커 280ms · 갭 140ms · 소음 바닥 비대칭 적응(아래 빠르게) · 스피커 160ms 보정.
> - **배너 1줄 상태** — `🎵 재생 중 · 말하면 볼륨 낮춰 듣는 중`(VAD 청취 중, `__whisperNativeOnBargeIn(false,'listening')`) → `👂 명령 듣는 중...`(더킹 중) → 복귀 시 `🎵 미디어 재생 중 · 질문 대기 멈춤`. JS `state.bargeIn.listening`.
> - **🔑 키워드 캐치(부분 일치) 폴백 (`MusicCommandParser.parseKeywordFallback` · JS `parseMusicKeywordFallback` · `BargeInIntentClassifier`)** — 종료·꺼줘·꺼·스톱·스탑·그만·중지·정지→STOP / 멈춰·일시정지·잠깐·쉬어→PAUSE / 다음곡·다음·스킵·넘겨→NEXT / 이전곡·이전·앞곡→PREV / 다시·계속·이어서·재생(짧은 명령형만)→RESUME / 다시 시작·처음부터→RESTART / 크게·키워·볼륨업→VOL_UP / 작게·줄여·볼륨다운→VOL_DOWN / 음소거·조용히→MUTE / 셔플·랜덤→SHUFFLE / 반복→REPEAT. 오탐 가드: 날씨·시간·일정·버스·뉴스·주·월·년·언제·누가·어디·왜·몇, 의문·이야기체 어미, 목록, “비서 중지”(=stop_assistant), “이어서 써 줘”·“계속 알려줘”·“음악 좀 조용히 해 줄래”, “노래 재생해줘”→play_music.
> - 새 APK `documents/실시간_AI_귓속말_코치.apk` **31,504,331바이트 · MD5 `2c9e399fd0dd9fe785ee50a5d98db92a`**(CN=Whisper Coach · SHA-256 `9de6486a…` 동일 서명) · 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `d08b7a4bf3cef1410c5ed229fc0c195c`.
> - 테스트: JUnit/Robolectric **441개** · `verify_web_bridge.py` **748/748** · `verify_v144_music.py` **157/157** · `test_whisper.py` **795/795**.

> **v1.4.4 (2026-12-23) — 🎧 프로급 AI 음성 뮤직 컨트롤 · 🎙️ 바지인(3단계 볼륨 더킹: 발화 감지 → 0.2 흡음 → 명령·흡얼거림 판별 후 1.0 복귀)**
> - 정석호 님 요청: “ai비서도 말이야 예전에 뮤직플레어 많이 만들어봤는데 요즘 시대에 맞게 말로 다컨트롤가능하게 힘좀써바” → “좋아 지금 얘기한거부터 적용해줘” → “사용자 목소리가 들리면 플레이를 중단하고 대기모드로 명령듣도록” · “노래소리인지 부르는건지 명령인지 인지할수있을까?” → “좋아 그렇게 적용해줘”. `versionCode 34 · versionName 1.4.4` · 웹 v4.4 / 앱 1.4.4 · `APP_VERSION_FALLBACK { code: 34, name: '1.4.4' }` · `지금 버전 v1.4.4 · 빌드 34`.
> - **🧠 로컬 규칙 파서 (`MusicCommandParser.java` 신설 · JS `parseMusicControlCommand` 동일 규칙)** — 명확한 음악 명령은 지연 0초로 네이티브/JS 가 바로 해석하고, 구어체·문맥형(“좀 시끄럽네 소리 줄여 줄래?” 등)은 Gemini `app_action` 매핑도 함께 쓴다. 오인식(“소안로”→“소리 …” 등)·곡 제목(“희망사항 틀어줘”→검색 재생)은 침범하지 않는다. 지원 명령: ⏯️ 다음/이전 곡 · 일시정지 · 다시 재생 · 정지 · 처음부터 · 30초 앞으로/뒤로(분·초·한글 수사) · 1분 30초로 · 절반/50% 지점 · 이 곡만 반복/전체 반복/반복 끄기 · 셔플 켜기/끄기/순서대로 · 소리 키워/줄여 · 조금만 더 크게(±10%) · 음량 N%(0~100 제한) · 음소거/해제 · 1.5배속(0.5~2.0 제한)·원래 속도로·조금 빠르게/느리게(×1.25/÷1.25) · 지금 무슨 노래야?·다음 곡 뭐야?·재생목록 보여줘(화면 목록 카드 `queue-list`)·이 곡 빼줘·다음 곡으로 〈곡〉 넣어줘·아까 듣던 거 다시·방금 그 부분 다시(–10초)·이거 말고 딴 거 · 30분 뒤에 꺼줘·1시간 뒤에 꺼줘·취침 예약 취소·취침 타이머 몇 분 남았어? · 분위기 재생(신나는·조용한·드라이브·슬픈·수면·카페 — `MusicMoodMatcher.java` 메타데이터 매칭, 없으면 보유 곡 셔플 폴백). 하단 텍스트 입력칸도 같은 경로.
> - **🎚️ `LocalAudioHelper.java` 확장** — 플레이어 내부 `gain`(더킹 0.2f·450ms 페이드 복귀·새 곡은 항상 1.0) · `setSpeed`(`PlaybackParams` API 23+ 가드)·`changeSpeed`·`resetSpeed` · `seekBy`/`clampSeekMs` · 최근 재생 히스토리 20곡·`playHistoryPrev` · `removeCurrent`(`QueueRemoveResult`) · `insertNext` · `searchMood` · 취침 타이머(`setSleepTimer`·콜백 → `__whisperNativeOnSleepTimerFired`) · `stateJson` 에 `speed,gain,ducked,sleep*` 추가. 시스템 MEDIA 볼륨은 기존 `adjustVolume`·`setVolumePercent`·`adjustVolumePercent` 로만 바꾼다(더킹은 게인만). `InAppVideoPlayer.setVolume` 도 동영상에 같은 게인 적용.
> - **🎧 바지인 3단계 더킹 (`BargeInVad.java` · `BargeInController.java` · `BargeInIntentClassifier.java` · `BargeInListener.java` 신설)** — ① 재생 중 이어폰이면 낮은 하한(380)·300ms 지속 발화(스피커는 950·AEC 650·400ms, 배경 소음 적응 임계값, 120ms 갭 리셋, 저역 60Hz 쿵쿵거림 제거 밴드패스)을 `AudioRecord`(16kHz·20ms)로 감지. ② 발화가 지속되면 플레이어 내부 게인만 0.2f 로 더킹(**일시정지 아님**)하고 외부 인식기를 `pauseForBargeIn → resumeAfterBargeIn` 로 열어 명령을 듣는다(JS `__whisperNativeOnBargeIn(true,'duck')` · `OnMediaActive(false)` · `setMediaGuard(true)` 유지). ③ 판별: 음악·비서 명령/질문(`BargeInIntentClassifier` MUSIC_COMMAND/ASSISTANT_COMMAND/QUESTION)이면 기존 `onSpeech` 파이프라인으로 넘겨 실행하고 `bargeInHandled(act)` 뒤 1.0f 페이드 복귀, 흡얼거림·가사·무음(HUMMING)·무음 6초 타임아웃이면 **JS·TTS 로 넘기지 않고 조용히** 1.0f 복귀. 오탐 반복 시 1.5초×(n+1) 최대 10초 억제. 정지·일시정지 시 `exitBargeIn`→`resumeAfterBargeInHold` 로 같은 인식기를 즉시 재사용(기존 “정지 직후 먹통 없음” 유지), `forceResumeFromLocalMedia` 와 충돌 없음.
> - **🔗 브리지 (`WhisperBridge.java`)** — `seekByLocalAudio` · `setAudioSpeed` · `changeAudioSpeed` · `resetAudioSpeed` · `getVolumePercent` · `adjustVolumePercent` · `removeCurrentLocalAudio` · `insertNextLocalAudio` · `playHistoryPrevLocalAudio` · `getQueueList` · `setSleepTimer` · `cancelSleepTimer` · `getSleepTimer` · `playMoodLocal`(목록 1회 조회) · `playRandomOtherLocal` · `bargeInHandled` · `getBargeInState` 17개 추가. **🤖 JS (`work/gh_games/whisper/index.html`)** — 새 `app_action` 분기·카드·Gemini 프롬프트·`normalizeControlAction` 별칭(`speed`·`sleep`(객체 가능)·`volume` `fine_up/fine_down` 등)·`__whisperNativeOnBargeIn`·`__whisperNativeOnSleepTimerFired`·`window.__whisper` 훅 공개.
> - 도움말 · 버전 `APP_VERSION_FALLBACK { code: 34, name: '1.4.4' }` · 직전 1.4.3 APK 는 `work/whisper_apk/release_backup/실시간_AI_귓속말_코치_1.4.3.apk`. 새 APK `documents/실시간_AI_귓속말_코치.apk` **31,484,787바이트 · MD5 `4ff8b4e5a74fe2fc2014ac43b27ee7e0`**(CN=Whisper Coach · SHA-256 `9de6486a…` 동일 서명) · 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `f219e30bb4308a16c8565cf947cadd5e`.
> - 테스트: JUnit/Robolectric **429개**(+46: `MusicCommandParserTest`·`MusicMoodMatcherTest`·`BargeInVadTest`·`BargeInControllerTest`·`BargeInIntentClassifierTest`·`WhisperV144Test`) · `verify_web_bridge.py` **748/748** · `verify_v144_music.py` **122/122** · `test_whisper.py` **795/795** · Drive 교체(`1ccFZajfZl5G1IBc5OjBupQW_qlB4zXxq`, `1vKHLTnLWngG8wy7TF8aOUCrxwWv-iBUP`) 재다운로드 MD5/바이트 일치 · anyone reader 유지.


> **v1.4.3 (2026-12-22) — 🔧 다음 곡 먹통 수정 · 🎤 가수·키워드 노래 전체 재생 · 🎬 음악↔전체화면 동영상 자동 전환 · 📝 리치 마크다운 답변 (`#45217` · `#45267` · `#45280` · `#45342`)**
> - 정석호 님 제보(`#45217`: “다음곡이 없을때 다음곡 틀어달라고했던 그다음 부터 먹통”) + 추가 요청 `#45267`(“변진섭 노래 틀어줘 하면 변진섭 곡 몽땅 틀어줘”) · `#45280`(확장자에 따라 음악/전체화면 동영상 플레이어 자동 선택) · `#45342`(Gemini 답변을 100%로: 리치 마크다운 답변란) 반영. `versionCode 33 · versionName 1.4.3`.
> - **🔧 다음 곡 먹통 (`SpeechBridge.java`)** — 미디어 재생 중(`pausedByMedia`) 정지·다음 곡 명령 대기 상태에서 스피커 TTS(예: “다음 곡이 없어요” 안내)가 한 번 나오면 `enterTtsHold()` 뒤 TTS 종료 시 `pausedByMedia` 때문에 그냥 리턴해 인식기가 영구히 멈추던 버그. 이제 TTS 종료 뒤에도 `ttsHold=false` → 정지·플레이어 명령 대기 세션을 정상 재시작한다.
> - **🔧 `WhisperBridge.nextLocalAudio()` no_queue + 내장 재생 아님** → `forceResumeFromLocalMedia()` 로 `pausedByMedia`·외부 오탐 즉시 해제 · `MainActivity.onBackPressed()` 는 전체화면 동영상 오버레이를 먼저 닫는다.
> - **🎵 JS (`work/gh_games/whisper/index.html`)** — `next_music` ended → 즉시 `applyMediaActiveState(false,'local-stop')` + 카드 `markMusicCardsReplay('stopped')`; 실패(`no_queue`)인데 `isLocalAudioPlaying()` false 면 같은 정리; 앱 명령 실행 뒤 `clearLiveInterimAfterCommand()` 로 `🎤 듣는 중...` **“다음 곡”** interim 자막 잔존 제거.
> - **🎤 가수·키워드 전체 재생 (`LocalAudioHelper.java` · `LocalVideoHelper.java`)** — `isKeywordMatch`(정규화·모음접기 포함 매칭, 2-gram 약한 오탐 제외) · `rankAllKeywordMatches`(MAX_RESULTS 제한 없음) · `searchAllMatchesWithVideo`(음악+동영상) — “변진섭 노래 틀어줘” → 매칭된 곡 전부를 `queue:true, keywordQueue:true` 큐로 재생, 카드 `🎵 내 폰 재생 중 (1/N): 제목 - 가수` + `⏭️ 다음 곡`.
> - **🎬 확장자 기반 플레이어 자동 전환 (`LocalAudioHelper.AudioItem.mediaType` · `VideoSink` · `InAppVideoPlayer.java` 신설)** — 큐 항목이 오디오면 내장 음악 엔진, 동영상(`.mp4` 등)이면 앱 안 **전체화면 `VideoView` 오버레이**(제목 `🎬 label (i/N)` · ⏮️ ⏯️ ⏭️ ⏹️ 닫기 · 시크바 · 📺 외부 앱)로 자동 전환. 동영상 종료(OnCompletion) → 다음이 MP3 면 오버레이 닫고 음악 모드로, 동영상이면 계속 전체화면. `LocalVideoHelper.isExcludedVideo` 로 화면녹화·스크린샷·통화녹음 등 잡파일 제외, `listAllMedia()`·`playAll` 은 음악+동영상 혼합 큐. 웹은 `mediaTypeOfItem` + `webMixed*` (`<audio>` ↔ `#webVideoOverlay` `<video>`).
> - **📝 Gemini 풀 출력 + 리치 마크다운 답변 (`#45342`)** — 일반 질문 `maxTokens` 700 → **4096**, 코딩 요청 3200 → **8192**. “3~5문장 구어체만, 마크다운 금지” 제약을 풀고 `[답변 형식 — 리치 마크다운]` 지침 추가. `renderMarkdownToSafeHtml()` (escape 선행 · http/https 링크만 · 헤딩/굵게/기울임/취소선/인라인 코드/목록/표 `.md-table-wrap`/인용/펜스 코드 블록 + 개별 📋 복사) 로 `🤖 AI 답변` 카드 본문 렌더링 + `📋 답변 복사` 버튼. 귀(TTS)는 `stripMarkdownForTts`(표 구분선 제거 추가)로 정제하고, 500자 초과 또는 표·코드 위주 답변은 `answerTtsSummary` 로 앞 핵심 2~3문장(≤380자)만 읽고 “자세한 내용은 화면 답변을 확인해 주세요.”로 마무리(짧은 답변은 전체 낭독).
> - 도움말 `🔧 다음 곡 먹통 수정 · 가수·키워드 노래 전체 재생 (v1.4.3)` · `APP_VERSION_FALLBACK { code: 33, name: '1.4.3' }` · `지금 버전 v1.4.3 · 빌드 33` · `웹 v4.3 / 앱 1.4.3`. 직전 1.4.2 APK 는 `work/whisper_apk/release_backup/실시간_AI_귓속말_코치_1.4.2.apk`(MD5 `23028cc9989f840b79f85c260570258d`) 로 백업. 새 APK `documents/실시간_AI_귓속말_코치.apk` **31,434,799바이트 · MD5 `1d5eea0504beb16208d99317dac9a404`** · 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `612a9ed7d42e358b2d59a53928dc3203`.
> - 테스트: JUnit/Robolectric **383개**(+14 `WhisperV143Test`) · `verify_web_bridge.py` **748/748**(+23 `[AC]`) · `test_whisper.py` **795/795** · Drive 교체 검증 MD5/크기 일치.


> **v1.4.2 (2026-12-21) — 🎧 다른 앱 위에서도 백그라운드 음성인식 (직접 AudioRecord VAD · Gemini inlineData audio/wav · 알림 상태 · 무음 미리보기 오탐 방지)**
> - 정석호 님 제보(`#44420`: Brave 로 `m.youtube.com/results?search_query=따뜻한` 검색 화면을 띄워 둔 상태에서 “이 상태에서처럼 대기 중인데도 음성 인식이 안 돼.”) 반영. `versionCode 32 · versionName 1.4.2`.
> - **원인** — ① 안드로이드 12~14 삼성 One UI 에서 다른 앱이 화면에 떠 있을 때 백그라운드 앱이 외부 `SpeechRecognizer`(Google/삼성 프로세스)를 호출하면 OS 백그라운드 마이크 제한으로 오디오가 무음 처리되거나 인식기가 멈춘다. ② 모바일 유튜브 웹(m.youtube.com) 검색 결과의 무음 자동 미리보기(`<video muted autoplay>`)가 `AudioPlaybackConfiguration` 에 `PLAYER_STATE_STARTED` 를 띄워 `pausedByMedia` 로 오탐할 수 있다(`isMusicActive()` 는 false).
> - **🎧 백그라운드 직접 마이크 인식 (`BackgroundVoiceListener.java` 신설 + `WhisperForegroundService`)** — `MainActivity.onPause()` → `WhisperBridge.onAppBackgrounded()` 에서 상시 대기(`want == true`)이고 통화 중이 아니면 외부 `SpeechRecognizer` 세션을 잠시 끄고(`SpeechBridge.pauseForBackground()`) `WhisperForegroundService` 안에서 **직접 `AudioRecord`(16kHz · MONO · 16-bit PCM · VOICE_RECOGNITION)** 를 열어 백그라운드에서도 OS 제한 없이 마이크를 점유한다. RMS 기반 VAD: 배경 소음 적응 임계치(절대 하한 350 + 소음 ×3) · 연속 3프레임(60ms) 발화 시작 · 말 끝 무음 1.1초(`SILENCE_COMMIT_MS=1100`) 후 확정 · 최대 12초(`MAX_UTTERANCE_MS=12000`) 강제 확정 · 발화 0.4초(`MIN_UTTERANCE_MS=400`) 미만은 소음으로 버림. TTS 재생 중(`isTtsBusy()`)·스피커 잔향 가드(`ttsGuardUntil`)·통화 중(`pausedByCall`)·외부 미디어 재생 중(`pausedByMedia` / `MediaPlaybackDetector`)에는 버퍼를 비우고 녹음하지 않는다. 확정 발화는 44바이트 WAV 헤더를 붙여 Base64 로 `window.__whisperNativeOnBackgroundAudio(base64Wav)` 에 전달한다.
> - **🎧 JS (`work/gh_games/whisper/index.html`)** — `window.__whisperNativeOnBackgroundAudio(b64)` → `handleBackgroundAudio(b64)` 가 현재 모드(AI 비서/자동·번역·메모)에 맞춰 Gemini 에게 `inlineData: { mimeType: 'audio/wav', data: b64 }` 를 보내 전사(`heard`) + 답변/액션(`reply`·`app_action`)을 한 번에 받는다. AI 비서/자동은 `heard` 를 대화창에 기록하고 `reply` 를 기존 `parseAIResponse`·`executeAppControl`(open_youtube·play_music·stop_music·set_mode 등)·`deliverAnswer` 파이프라인으로 처리해 양쪽 귀(C) TTS 로 즉시 답한다. 🌐 번역은 `translation` 을 번역 카드로 띄우고 상대방 채널(L) 귀속말로, 📝 메모는 전사 텍스트만 `handleMemoUtterance(..., 'background-audio')` 로 조용히 추가한다. 잡음·무의미한 소리는 `{"silence":true}` → 무시. 미디어 가드 중에는 전송을 건너뛰고, Gemini 키가 없으면 안내 토스트만 띄운다. 기록 훅 `getBgAudioLog()`.
> - **🎧 화면 복귀** — `MainActivity.onResume()` → `WhisperBridge.onAppForegrounded()` 가 백그라운드 인식기를 즉시 중지(`AudioRecord` release)하고 기존 실시간 `SpeechRecognizer` 를 즉시 재개한다(`SpeechBridge.resumeAfterBackground()`).
> - **🔔 상시 대기 알림 상태 실시간 반영 (`WhisperForegroundService.updateStatus`)** — 알림 본문이 `🎧 듣는 중` / `🎧 다른 앱 위에서 대기 중` / `🎵 미디어 재생으로 일시정지` 로 바뀐다(`updateStatus(Context, String)` · `currentStatus()`).
> - **🌐 Brave 유튜브 검색 무음 미리보기 오탐 방지 (`MediaPlaybackDetector.decide/decideOtherApps`)** — `PLAYER_STATE_STARTED` 트랙이 있어도 `musicActive == false` 면 false(실제 소리가 나지 않는 무음 인라인 미리보기). 기존 테스트 계약에 맞춰 미디어 재생 시험에는 `ShadowAudioManager.setIsMusicActive(true)` 를 추가했다.
> - 도움말 `🎧 다른 앱 위에서도 백그라운드 음성 인식 (v1.4.2)` · `APP_VERSION_FALLBACK { code: 32, name: '1.4.2' }` · `지금 버전 v1.4.2 · 빌드 32` · `웹 v4.2 / 앱 1.4.2`. 직전 1.4.1 APK 는 `release_backup/실시간_AI_귓속말_코치_1.4.1.apk`(MD5 `a4f3f359ac1b235a57ed9dbcea6b9dae`) 로 백업. 새 APK `documents/실시간_AI_귓속말_코치.apk` **31,424,851바이트 · MD5 `23028cc9989f840b79f85c260570258d`** · SHA-256 `7b0a9f0189c465411de8d2d6e242101400ef6827f39c44ac44a074b01f3443aa` · 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `3c532f81121062558f0b402d748fb920`.
> - 테스트: JUnit/Robolectric **369개**(+16 `WhisperV142Test`) · `verify_web_bridge.py` **725/725**(+12 `[AB]`) · `test_whisper.py` **795/795**(+13 `[38]`) · 라이브 스모크 **51/51**(+1).

> **v1.4.1 (2026-12-21) — 🌐 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식 (`#44357`)**
> - 정석호 님 제보(`#44357`: “유튜브나 미디어 창이 열려 있는 경우 음성인식 안 됨” → “2번: 유튜브를 멈추고 비서 화면으로 돌아왔는데도 안 됨”) 반영. `versionCode 31 · versionName 1.4.1`.
> - **원인** — Brave/크롬/유튜브 앱은 영상을 일시정지하고 비서 앱으로 돌아와도 OS(`AudioPlaybackConfiguration` · `isMusicActive()`)에 무음 `AudioTrack` 을 `STARTED` 또는 `STATE_UNREADABLE + isMusicActive=true` 로 남겨 둔다. 그 때문에 비서 화면으로 복귀(`onResume`)해도 `pausedByMedia=true` · `state.mediaActive=true` 가 풀리지 않아 음성인식이 먹통이 됐다.
> - **앱 네이티브 (`WhisperBridge.onAppForegrounded()` · `MainActivity.onPause()` → `onAppBackgrounded()`)** — 내장 MP3 재생 중이 아니면 비서 화면 복귀 즉시 `pausedByMedia=false` · `mediaResumeRunner` 취소 · `window.__whisperNativeOnMediaActive(false)` 통지 · `speechBridge.resumeAfterMedia()` + `speechBridge.onAppForegrounded()` 로 복구한다. 포그라운드에 있는 동안은 `foregroundMediaCleared=true` 로 남아 있는 외부 트랙 스냅샷 때문에 다시 잠기지 않게 하고, `MainActivity.onPause()`(백그라운드)에서 `foregroundMediaCleared=false` 로 리셋해 상시 대기 중 외부 음악 보호를 다시 켠다. 내장 MP3 재생 중에는 화면 위에서도 질문 대기를 멈춘다.
> - **`MediaPlaybackDetector` STATE_UNREADABLE 폴백 제거** — `decide()` · `decideOtherApps()` 에서 `getPlayerState()` 를 읽지 못한 트랙을 `isMusicActive` 만으로 재생 중이라 보던 폴백을 제거했다(트랙 목록 자체를 못 읽는 환경도 `false`). **명확히 `PLAYER_STATE_STARTED` 가 확인된 외부 미디어 트랙만 `true`** — 일시정지/창 열림 상태의 오탐을 막는다.
> - **웹/JS (`work/gh_games/whisper/index.html` → `python3 tools/patch_html.py`)** — `APP_VERSION_FALLBACK { code: 31, name: '1.4.1' }` · `지금 버전 v1.4.1 · 빌드 31` · `웹 v4.1 / 앱 1.4.1` · 도움말 `🌐 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식 (v1.4.1)` 추가.
> - 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `2bbd063d3ec6230e145c51eee3c51e52` · APK MD5 `a4f3f359ac1b235a57ed9dbcea6b9dae` (31,403,459바이트).
> - 테스트: JUnit/Robolectric **353개**(+8 `WhisperV141Test`) · `verify_web_bridge.py` **713/713**(+4 `[AA]`) · `test_whisper.py` **781/781**(+8 `[37]`) · 라이브 스모크 **50/50**(+1).

> **v1.4.0 (2026-12-21) — ⚡ 일시정지·정지·자연 종료·미디어 멈춤 즉시(0초~0.2초) 음성인식 복귀 (`#44296`)**
> - 정석호 님 제보(`#44296`: “일시정지 나 미디어가 멈추면 바로 음성인식 대기로 돌아가도록 / 지금도 정지중에 인식이 잘안되”) 반영. `versionCode 30 · versionName 1.4.0`.
> - **⚡ JS 선제 해제 0ms** — `pause_music`(음성 “일시정지”) · `proMusicPause`(플레이어 ⏯️) · `stop_music`(음성 “음악 정지”) · `stopLocalMusicFromCard`(카드 ⏹️ 정지) 4곳 모두 네이티브 통지를 기다리지 않고 즉시 `applyMediaActiveState(false, 'local-stop')` → 미디어 배지(`#mediaBadge`)·질문 필터(`shouldPauseListeningForMedia`)를 0ms 만에 해제한다.
> - **⚡ 앱 네이티브(함께 배포된 v1.4.0 APK)** — `WhisperBridge.forceResumeFromLocalMedia()` 로 정지·일시정지·자연 종료·목록 끝에서 즉시 `pausedByMedia=false` + `__whisperNativeOnMediaActive(false)` + 1.8초 잔향 가드(`LOCAL_AUDIO_STOP_GUARD_MS=1800L`) + `speechBridge.resumeAfterMedia()`. 삼성 One UI 의 `MediaPlayer` 잔향(우리 앱 UID 트랙 STARTED)은 `MediaPlaybackDetector.isOtherAppActiveNow()` 로 무시하고 다른 앱 트랙만 감지한다. `SpeechBridge.resumeAfterMedia()` 는 같은 인식기를 80ms(`MEDIA_RESUME_FAST_DELAY_MS`) 만에 재사용해 다시 듣고, 외부 미디어 멈춤 지연은 `MEDIA_RESUME_DELAY_MS` 800ms → **200ms** 로 단축했다.
> - 도움말 `⚡ 일시정지·정지 즉시 음성인식 복귀 (v1.4.0)` · `APP_VERSION_FALLBACK { code: 30, name: '1.4.0' }` · `지금 버전 v1.4.0 · 빌드 30` · `웹 v4.0 / 앱 1.4.0`. 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `7d89756d55ba9c5787e70eb75dc66ccb` · APK MD5 `da28dd80a51e0717d3ba67549cb8c7c4` (31,403,107바이트).
> - 테스트: JUnit/Robolectric **345개**(+11 `WhisperV140Test`) · `verify_web_bridge.py` **709/709**(+7 `[Z]`) · `test_whisper.py` **773/773**(+9 `[36]`) · 라이브 스모크 **49/49**(+1).
>

> **v1.3.9 (2026-12-20) — 🎶 프로 뮤직 플레이어(정지한 곡 다시 재생 · 일시정지 · 이전곡 · 시크바 · 셔플/반복) + 🛟 음성인식 멈춤 자가복구 3종 (`#44183`, `#44245`)**
> - 정석호 님 지시(`#44183`: “한번정지한 음악은 다플레이 할수없는데 다시플레이 할수있게해주고 전문가수준의 플레이어로 업그레이드해줘”)와 `v1.3.8` 실기기 스크린샷 제보(`#44245`: Brave 복귀 + 스피커 모드 + 음악 재생 뒤 “다시 듣는 중… (ko-KR)”에 멈춰 음성인식이 안 됨)를 함께 반영했다. `versionCode 29 · versionName 1.3.9`.
> - **🎶 프로 뮤직 플레이어** — 입력창 바로 위 고정 미니 플레이어 `#proMusicPlayer`(`flex-shrink:0` · 대화창 아래 · 겹침/스크롤 없음): 곡 제목 · 가수/순번(`3/41`) · `<input type=range>` 시크바 + `01:24 / 03:45` 실시간 시간 · **🔀 셔플 · ⏮️ 이전 · ⏯️ 재생/일시정지 · ⏭️ 다음 · 🔁 반복(끔/전체/1곡)** · `✕` 닫기. 재생 중 500ms 마다 네이티브가 보내는 `__whisperNativeOnLocalAudioProgress(stateJson)` 로 시크바·시간을 갱신하고(손으로 끄는 동안엔 멈춤), 시크바를 놓으면 `WhisperNative.seekLocalAudio(ms)`.
> - **▶️ 정지한 곡도 다시 재생** — ⏹️ 정지·곡 종료 뒤에도 플레이어는 사라지지 않고 **`▶️ 다시 재생`** 으로 대기하며, 대화 카드 버튼도 `⏹️ 정지됨`(비활성)이 아니라 `▶️ 다시 재생`(살아 있음)으로 바뀐다. 탭 한 번 → `WhisperNative.resumeLocalAudio()` 가 완전 정지면 멈췄던 목록의 그 곡을 처음부터, 일시정지였으면 그 지점부터 이어 재생(그 뒤 카드 버튼은 다시 `⏹️ 정지`).
> - **음성 명령 확장** — “일시정지/잠깐 멈춰”→`pause_music` · “다시 틀어줘/이어서 틀어줘/재개해줘”→`resume_music` · “이전 곡/앞 곡/전 곡”→`prev_music` · “셔플 켜줘/꺼줘”→`shuffle_music(on/off)` · “반복 켜줘/한 곡 반복/전체 반복/반복 꺼줘”→`repeat_music(all/one/off)` (Gemini `app_action` 도 동일 · 재생 중에도 `isMediaPlaybackCommandText` 로 통과 · 안내 TTS 생략). 카드: `⏸️ 음악 일시정지` · `▶️ 다시 재생 …` · `⏮️ 이전 곡 …` · `🔀 셔플 켜짐/꺼짐` · `🔁 한 곡 반복/전체 반복/반복 꺼짐`.
> - **🛟 음성인식 멈춤 자가복구 3종 (앱)** — ① `SpeechBridge` onReadyForSpeech 3.5초 무응답 워치독(인식기 destroy→150ms 뒤 새로 생성) · ② `pausedByMedia` 중 CLIENT/BUSY/AUDIO 오류면 인식기 재생성 · ③ `MainActivity.onResume()` → `SpeechBridge.onAppForegrounded()`(외부 앱 복귀 시 세션 150ms 뒤 깨움).
> - 도움말 `🎶 프로 뮤직 플레이어 (다시 재생·일시정지·이전곡·탐색바·셔플/반복) (v1.3.9)` · `APP_VERSION_FALLBACK { code: 29, name: '1.3.9' }` · `지금 버전 v1.3.9 · 빌드 29` · `웹 v3.9 / 앱 1.3.9`. 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `5f7d3bfe4fd73b7f607b94669781f9ee` · APK MD5 `442c3b44d7b19f23069cd8e1c7f8ae95`.
> - 테스트: JUnit/Robolectric **334개**(+20 `WhisperV139Test`) · `verify_web_bridge.py` **702/702**(+33 `[Y]`) · `test_whisper.py` **764/764**(+26 `[35]`) · 라이브 스모크 **48/48**(+1).
>


> **v1.3.8 (2026-12-20) — 🎬 동영상은 폰 동영상 플레이어로 · 🎵 음악은 MP3만 · ✉️ 문자 즉시 발송(SEND_SMS 승인 #44167)**
> - 정석호 님 지시(`#44134`: “동영상은 동영상플레이어로 mp3만 음악으로”)와 선택 카드 승인(`#44167`: “⚡ 묻지 않고 바로 발송 — 오타·오발송 주의, SEND_SMS 추가”)을 반영했다. `versionCode 28 · versionName 1.3.8`.
> - **🎬 동영상은 폰 동영상 플레이어로** — “동영상 틀어줘”·“비디오 틀어줘”·“영상 틀어줘” → `play_video(__ALL_VIDEO__)`, “OOO 동영상 틀어줘”·“OOO 영상 재생해줘” → `play_video(OOO)` (음악 `play_music` 과 분리). 앱은 `LocalVideoHelper` 로 MediaStore 동영상을 찾아 `ACTION_VIEW · video/*`(읽기 URI 권한)로 폰의 기본 동영상 플레이어를 연다. 카드 **🎬 동영상 플레이어 실행: 제목**(안내 TTS 생략) · 권한 1회 요청 콜백 `__whisperNativeOnVideoPermissionResult` · 폰에 없으면 유튜브(Brave 우선) 폴백 · 제목 없는 일반 요청인데 0개면 안내 카드. “유튜브에서 OOO 동영상 찾아줘”는 기존 `open_youtube` 유지.
> - **🎵 음악은 `.mp3` 만** — `LocalAudioHelper` 의 음악 허용 확장자를 `.mp3` 로 좁혀 `.m4a`·`.amr`(통화·음성 녹음)·`.flac`·`.wav`·`.ogg` 등은 음악 목록·검색에서 제외.
> - **✉️ 문자 즉시 발송 (`SEND_SMS`)** — “아내한테 5분 늦는다고 문자 보내줘”처럼 말하면 문자 앱 화면만 열지 않고 `WhisperNative.sendSmsDirect` 로 `SmsManager` 를 통해 바로 발송한다(장문·한글은 `divideMessage` → `sendMultipartTextMessage`, 단문은 `sendTextMessage`). 카드 **✉️ 문자 발송 완료: 이름(번호)** + 보낸 내용 + C TTS “문자를 보냈어요.”. `SEND_SMS` 권한은 1회 요청(`__whisperNativeOnSmsPermissionResult`) · 권한 거부·발송 실패 시에만 기존 `ACTION_SENDTO` 문자 앱 화면으로 폴백. `CALL_PHONE`·`CAMERA` 는 여전히 넣지 않는다.
> - 도움말 `🎬 동영상은 폰 동영상 플레이어로, 음악은 MP3만 재생 (v1.3.8)` · `APP_VERSION_FALLBACK {code:28,name:'1.3.8'}` · `지금 버전 v1.3.8 · 빌드 28` · `웹 v3.8 / 앱 1.3.8`. 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `1ff14ca0a04b2b3bb5f5953fa9bb62ca`.
> - 테스트: JUnit/Robolectric **314개**(+18 `WhisperV138Test`) · `verify_web_bridge.py` **669/669**(+13 `[X]`) · `test_whisper.py` **738/738**(+16 `[34]`) · 라이브 스모크 **47/47**(+1).
>

> **v1.3.7 (2026-12-20) — 🔧 정지 직후 인식기 잠김 완전 수정 · 🎵 정지 안내 TTS 생략 · 🎬 .mp4/화면녹화 파일 제외**
> - 정석호 님 실기기 스크린샷(`attachments/2026-12-20/17991-5296648e615243778d47e3487ba6714a.jpg`) 제보(`#44095`)를 반영했다. `versionCode 27 · versionName 1.3.7`.
> - **🔧 “음악 정지” 직후 인식기 잠김(“다시 듣는 중…” 먹통) 완전 수정 (`SpeechBridge.resumeAfterMedia`)** — v1.3.6 은 “음악 정지” onResults 가 `scheduleRestart(0)` 로 방금 연 세션을 `resumeAfterMedia()` 가 `recreateNext = true; sessionActive = false; newSession();` 으로 destroy 하고 0ms 만에 다시 만들어 삼성 SpeechRecognizer 가 잠겼다. 이제 `resumeAfterMedia()` 는 `pausedByMedia=false; ttsHold=false; silenceStreak=0; recoveryStreak=0;` 만 정리하고 `resumed` 를 알릴 뿐 **절대 `recreateNext = true`·`destroyRecognizer()` 로 인식기를 파괴하지 않는다**. 이미 `sessionActive` 이거나 `restartPending`(restartRunner 예약)이면 그대로 두고, 세션도 예약도 없을 때만 `scheduleRestart(120ms)` 로 기존 인식기를 재사용해 부드럽게 다시 연다. `newSession()` reuse 분기에서 `pausedByMedia=false` 이면 `muter.mute(READY_GUARD_MS)` 가 정상 적용된다. `stop()`·`enterTtsHold()` 에서 `restartPending` 도 함께 정리.
> - **🎵 정지 안내 TTS 생략 (`index.html` `executeAppControl`)** — `stop_music`(“네, 음악을 정지했어요.”·“지금 재생 중인 음악이 없어요.”)은 `speakWhisper` 를 부르지 않고(`skipTtsStopMusic`, `musicLog({op:'tts_skipped', reason:'stop_music'})`) 화면 카드 `⏹️ 음악 정지` 로만 알린다 — 정지 직후 TTS 가 `onTtsStart`/`ttsHold`/마이크와 겹쳐 인식기 재시작을 방해하지 않게.
> - **🎬 .mp4·동영상·화면녹화 파일 제외 (`LocalAudioHelper.isExcludedAudio`)** — `Screen_Recording_20261107_074217_Brave.mp4` 같은 영상이 `MediaStore.Audio.Media` 목록에 섞이던 문제. 확장자가 있으면 순수 오디오(`.mp3 .flac .m4a .wav .ogg .aac .opus .wma .amr`)만 허용하고 `.mp4 .mkv .avi .mov .webm .3gp .m4v .ts .wmv .flv` 는 무조건 제외(확장자 없는 시험용 DISPLAY_NAME 은 기존 호환 유지). 경로·파일명에 `Screen_Recording`·`Screenshot`·`Movies`·`DCIM`·`Pictures`·`Video`·`화면 녹화`·`화면녹화` 가 있으면 무조건 제외. 전체 목록(`listAllAudio`)·검색(`searchAudio`) 모두 적용.
> - 도움말 `🔧 정지 직후 인식기 잠김 완전 수정 (v1.3.7)` · `🎬 동영상·화면녹화 파일은 음악 목록에서 제외 (v1.3.7)` · 버전 `APP_VERSION_FALLBACK {code:27,name:'1.3.7'}` · `지금 버전 v1.3.7 · 빌드 27` · `웹 v3.7 / 앱 1.3.7`. 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `c8c69a2fe309ed579dbf1afb194274a1`.
> - 테스트: JUnit/Robolectric **296개**(+10 `WhisperV137Test`) · `verify_web_bridge.py` **656/656**(+4 `[W]`) · `test_whisper.py` **722/722**(+8 `[33]`) · 라이브 스모크 **46/46**(+1).
>
> **v1.3.6 (2026-12-20) — 🔧 정지 후 음성명령 수정 · 🎵 “노래 틀어줘” 폰 안 전체 목록 연속 재생 · ⏭️ 다음 곡 · 🔇 통화 녹음 제외**
> - 정석호 님 요청(`#43975`: “플레이 중지후 음성명령에 반으이 없어”, `#44008`: “노래틀어줘라고했을때 한곡만 트는게아니라 폰안에 전체목록을 플레이하도록 / 곡을지정하여 요청시는 한곡만”, `#44029`: “통화 녹음 캍은건 제외하겠지?”)을 반영했다. `versionCode 26 · versionName 1.3.6`.
> - **🔧 정지 직후 음성명령 무반응** — 카드 ⏹️ 정지 버튼(`WhisperNative.stopLocalAudio`)도 “음악 정지” 명령처럼 1초 유예 + 즉시 비서 대기 복귀(`applyMediaActiveState(false,'stop_command')`). 네이티브 `pauseForMedia()` 가 화면에 partial 로 떠 있던 명령을 버리지 않고 확정해 올리고(`flushPendingCommit`), `resumed` 때 실시간 자막을 비운다.
> - **🎵 전체 목록 연속 재생** — “노래 틀어줘”·“음악 틀어줘”·“음악 켜줘”·“내 폰 노래 재생해줘”·“아무 노래나 틀어줘”처럼 곡을 지정하지 않으면 `MUSIC_PLAY_ALL='__ALL__'` → `searchAndPlayLocalAudio('__ALL__')` → 폰 안 전체 목록(제목 가나다순)을 큐로 1번 곡부터 연속 재생. 카드 `🎵 내 폰 전체 재생 중 (1/N): 제목 - 가수` + **⏭️ 다음 곡**(`nextLocalAudio`) + ⏹️ 정지. “다음 곡/다음 노래/다음 트랙/next song” 명령(`isMediaNextCommandText` → `next_music`). 특정 곡·가수 지정(“투애니원 틀어줘”·“코요태 순정 틀어줘”)은 1곡만. 정지 시 큐를 비운다.
> - **🔇 통화 녹음·음성 녹음·벨소리·알림음·효과음 제외** — `LocalAudioHelper.isExcludedAudio`: `IS_MUSIC != 0`, 알람·알림·벨소리 플래그 거부, 경로(`Recordings`·`Call`·`Voice Recorder`·`통화 녹음`·`Alarms`·`Notifications`·`Ringtones`·`Android/media`·`KakaoTalk`·`WhatsApp` …)·파일명(`통화 녹음`·`Call recording`·`Voice `·`녹음_` …)·15초 미만 효과음 제외. 전체 목록·검색 모두 적용.
> - 버전 `APP_VERSION_FALLBACK {code:26,name:'1.3.6'}` · `지금 버전 v1.3.6 · 빌드 26` · `웹 v3.6 / 앱 1.3.6`. 단독본 `documents/실시간_AI_귓속말_코치.html` MD5 `2c107334d05bb6764d2818b8f84a1879`.
>
> **v1.3.5 (2026-12-20) — 🎵 음악 겹침 없음 · 유사 제목 매칭 · 📐 대화창 크기 고정 · ⏹️ 재생 중 정지 명령**
> - 정석호 님 요청(`#43917`: 폰 음악 재생 시 안내 멘트와 재생 소리 겹침 · `코요태-순정`/`코요태_순정` 같은 유사 제목 · “대화창 크기 고정. 지금도 조금만 지나면 화면이 바뀜”, `#43933`: “음악이나 동영상 프레이시 이것은 허용 정지 / 정지명렁시 플레이정지하고 대기모드”)을 반영했다. `versionCode 25 · versionName 1.3.5`.
> - **🎵 음악 겹침(TTS 생략)** — 폰 음악이 바로 재생될 때 로컬·앱 조절·Gemini `play_music` 경로 모두 `speakWhisper` 안내 멘트를 생략하고 카드(`🎵 내 폰 음악 재생 중`)로만 알린다(`tts_skipped`, `skipTtsLocalMusic`). 유튜브 폴백 안내는 유지.
> - **🔎 유사 제목 매칭** — `LocalAudioHelper` 에 `tokenize`(구분자·트랙번호 분리) · `foldVowels`(ㅐ↔ㅔ·ㅓ↔ㅗ 등 모음 접기) · `tokenMatch` · `tokenCoverageScore` 추가. “코요태 순정/코요태-순정/코요태_순정/순정 - 코요태/코요테 순정” 모두 90점 이상, 다른 가수는 낮은 점수.
> - **📐 대화창 크기 고정** — 루트 `100dvh` 고정(`overflow:hidden`) · 대화 패널 `#transcriptList`(`flex:1 1 0;min-height:0;overflow-y:auto`) 안에서만 스크롤 · `.live` 높이 104px 고정(`overflow-y:auto`) · `#micStatus` 한 줄 고정 · 미디어/업데이트 배지는 헤더 아래 겹쳐 띄우는 배너(헤더 높이 불변) · 바닥 추적(`transcriptPinned`, 96px) 중일 때만 자동 스크롤(`scrollTranscriptIntoView`), 위로 올려 읽는 중엔 튕기지 않음.
> - **⏹️ 재생 중 정지 명령** — `APP_MUSIC_STOP_RE` 확장(“음악 정지”·“노래 꺼”·“재생 중지”·“동영상 멈춰”·“영상 꺼”·“그만 틀어”…) · `isMediaStopCommandText` · `shouldPauseListeningForMedia(source, text)` 가 재생 중에도 정지 명령만 통과(`stop_command_allowed`) · `stopMusic` 이 `stopMediaPlayback()`(내장 정지 + 외부 미디어 `KEYCODE_MEDIA_PAUSE` + 즉시 대기 복귀) 호출 후 배지 즉시 해제.
> - 버전 `APP_VERSION_FALLBACK {code:25,name:'1.3.5'}` · `지금 버전 v1.3.5 · 빌드 25` · `웹 v3.5 / 앱 1.3.5`.
> - 테스트: `verify_web_bridge.py` **635/635**(+18 `[U]`) · `test_whisper.py` **704/704**(+19 `[31]`).

> **v1.3.4 (2026-12-20) — 🌐 유튜브 링크 Brave 브라우저 우선 열기**
> - 정석호 님 요청(유튜브 앱 광고 재생 대신 폰에 설치된 `com.brave.browser` 로 먼저 열기 · `"그래"` 승인)을 반영했다. `versionCode 24 · versionName 1.3.4`.
> - **앱 네이티브** — `AndroidManifest.xml` `<queries>` 에 `com.brave.browser`·`com.brave.browser_beta` 등록. `AppIntents.isYoutubeUrl`(youtube.com·m.youtube.com·www.youtube.com·youtu.be 등, 위장 도메인 거부)·`installedBravePackage`·`braveViewIntent`. `WhisperBridge.openYoutubeSearch`·`openExternalUrl` 은 유튜브 URL 이면 Brave 설치 시 Brave 패키지 고정 `ACTION_VIEW` 로 먼저 열고(`openedWith:"brave"`), 미설치·실행 실패 시 일반 `ACTION_VIEW` 로 안전하게 폴백. 구글 웹 검색·지도·전화·문자 등 비유튜브 URL 은 기존 그대로.
> - **웹** — `openSearchAction` 이 `openedWith` 를 보존하고 `isBraveOpened(rec)` 품 추가. Brave 로 열리면 카드·귀 안내가 “Brave 브라우저에서 유튜브 '…' 검색 화면을 바로 열었어요.” · “폰에 저장된 파일이 없어 Brave 브라우저에서 유튜브를 바로 열었어요.” 로 바뀜(기존 응답은 기존 문구 그대로 하위 호환). v1.3.3 폰 안 MP3 우선 재생·⏹️ 정지 유지(폴백 유튜브만 Brave 우선).
> - 버전 `APP_VERSION_FALLBACK {code:24,name:'1.3.4'}` · `지금 버전 v1.3.4 · 빌드 24` · `웹 v3.4 / 앱 1.3.4` · 도움말 `🌐 유튜브 링크는 Brave 브라우저 우선 (v1.3.4)`. 테스트 `verify_web_bridge.py` **617/617** · `test_whisper.py` **685/685** · 라이브 스모크 **43/43**.

> **v1.3.3 (2026-12-20) — 🎵 폰 안 음악(MP3) 우선 검색·재생 → 없으면 유튜브**
> - 정석호 님 요청(`#43617`, `#43622`: "틀어달라고할때 폰안에 있는지 먼저검색하고 없으면 유트브로")을 반영했다. `versionCode 23 · versionName 1.3.3`.
> - **🎵 로컬 파서 `play_music` · `stop_music`** — `parseMusicRequest` 가 **"꿈꾸는 어른이 되었나요 틀어줘"**, **"OOO 노래 재생해줘"**, **"OOO mp3 틀어줘"**, **"OOO 들려줘"**, **"OOO 노래 켜줘"**, **"내 폰에 있는 OOO 틀어줘"** 같은 노래 재생 요청을 감지해 `play_music`(검색어 정리: `cleanMusicQuery` — "노래/음악/mp3/파일" 끝말·목적격 조사·"내 폰에 있는" 접두어 제거)으로 만든다. **"유튜브에서 ~ 찾아줘/틀어줘"** 처럼 유튜브를 직접 말하면 기존대로 `open_youtube`(곧바로 유튜브)이고, **"찾아서 들려줘"** 같은 검색 요청은 기존 검색·AI 흐름을 그대로 지킨다. **"음악 정지해줘"·"노래 꺼줘"** 는 비서 중지(`stop_assistant`)와 구분해 `stop_music` 으로 실행한다.
> - **① 폰 안 먼저 — `WhisperNative.searchAndPlayLocalAudio(query)`** — 앱이 `MediaStore.Audio.Media.EXTERNAL_CONTENT_URI` 에서 제목·가수·앨범·파일명을 조회해 **띄어쓰기·대소문자 무시 정확/부분/가수/2-gram 유사도(STT 오인식) 점수**로 가장 잘 맞는 곡(상위 5개)을 찾고, 찾으면 **우리 앱 내장 `MediaPlayer` 로 광고 없이 즉시 재생**한다. 화면 카드 **`🎵 내 폰 음악 재생 중: 제목 - 가수`** 와 **`⏹️ 정지`** 버튼(`button.act-music-stop`)을 보여 주고, 버튼을 누르면 `WhisperNative.stopLocalAudio()` 로 멈춘다. `playLocalAudio(uriOrId)`(MediaStore 오디오 content URI·숫자 id 만 허용) · `isLocalAudioPlaying()` 도 제공.
> - **② 없으면 유튜브 폴백** — 폰에 없거나(`not_found`), 오디오 권한이 없거나(`no_permission`), 재생 실패(`play_failed`), 웹 브라우저(브릿지 없음)면 곧바로 **유튜브**(Gemini 검색의 실제 영상 링크 `groundingChunks` 가 있으면 그 영상 → `▶️ 바로 보기`, 없으면 유튜브 검색 화면 → `▶️ 유튜브에서 바로 보기`)를 열고 **"폰에 저장된 파일이 없어 유튜브에서 바로 열었어요."** 라고 안내한다.
> - **오디오 권한** — `AndroidManifest.xml` 에 `READ_MEDIA_AUDIO`(Android 13+) · `READ_EXTERNAL_STORAGE` `maxSdkVersion="32"`(Android 12 이하, 읽기 전용 · 쓰기 권한 없음) 선언. 권한이 없으면 런타임 **1회만** 요청하고 결과를 `window.__whisperNativeOnAudioPermissionResult(granted, resultJson)` 로 JS 에 알려 이어서 처리하며, 거부됐으면 다시 묻지 않고 즉시 유튜브로 폴백한다.
> - **음악 재생 중 질문 오인 방지** — 우리 앱 내장 음악이 재생되는 동안(`isLocalAudioPlaying()==true`)에는 `WhisperBridge` 미디어 가드가 **질문 대기를 잠시 멈추고**, **`⏹️ 정지`** 를 누르거나 곡이 끝나면(`OnCompletionListener` → `__whisperNativeOnLocalAudioEnded`) **800ms 뒤 자동으로 다시 질문 대기**로 복귀한다. 우리 앱 TTS 안내와는 별개로 동작한다.
> - **Gemini `app_action` 통합** — `play_music(value: 검색어)`·`stop_music` 을 프롬프트에 추가했고, Gemini 가 노래 재생 요청에 `open_youtube` 를 줘도 **play_music(폰 먼저)** 로 돌려 실행한다. AI 경로에서도 폰에 없으면 grounding 실제 영상/유튜브 검색으로 폴백하며 폴백 안내 문구를 그대로 쓴다.
> - 도움말에 `🎵 폰 안 음악 먼저 재생 → 없으면 유튜브 (v1.3.3)` 항목 추가. 버전 표기 `APP_VERSION_FALLBACK {code:23,name:'1.3.3'}` · `지금 버전 v1.3.3 · 빌드 23` · `웹 v3.3 / 앱 1.3.3`. 테스트 훅 `parseMusicRequest`·`cleanMusicQuery`·`startMusicPlayback`·`finishMusicLocalResult`·`isImplicitMusicPlayQuestion`·`stopLocalMusicFromCard`·`getMusicLog`·`__musicLog` · 브릿지 메서드 +4(`searchAndPlayLocalAudio`·`playLocalAudio`·`stopLocalAudio`·`isLocalAudioPlaying`).
> - 테스트: JUnit/Robolectric **251개**(+17: `LocalAudioTest` 17 신규 · `NativeBridgeContractTest` 계약 갱신) · `verify_web_bridge.py` **610/610**(+22 `[S]`) · `test_whisper.py` **676/676**(+12, `[29] v1.3.3`) · 라이브 스모크 **42/42**(+1).

> **v1.3.2 (2026-12-20) — 🎵 미디어 '실제 재생 중'일 때만 질문 대기 멈춤 정밀화 · 배지 탭 이번 재생만 듣기 안전망**
> - 정석호 님 실기기 제보(`#43599`: "유트브창이 열려만 있어도 플래이중일때만 정지 열려만있을땐 들어야할텐데")를 해결했다. `versionCode 22 · versionName 1.3.2`.
> - **🎵 미디어 실제 재생 중일 때만 멈춤 (네이티브 `MediaPlaybackDetector.java` 신규 + `WhisperBridge`)** — ① `STREAM_MUSIC` 볼륨이 0(완전 음소거)이면 소리가 안 나므로 false. ② Android 8.0+ `AudioManager.getActivePlaybackConfigurations()` 를 순회해 `AudioAttributes.getUsage()` 가 미디어/게임 계열(`USAGE_MEDIA`·`USAGE_GAME`·`USAGE_UNKNOWN`)인 트랙만 보고(내비 안내·알람·벨소리·통화 등 제외), 각 트랙의 숨김 API `getPlayerState()`(PLAYER_STATE_STARTED=2)·`getClientUid()` 를 리플렉션으로 안전하게 읽는다. 트랙 목록이 비어 있거나 모든 미디어 트랙이 PAUSED(3)/STOPPED(4)/IDLE(1) 이면 **false — 유튜브 창만 열림·일시정지 상태에서 정상 청취**. 우리 앱 UID 트랙이면서 우리 TTS 가 말하는 중이면 제외, **STARTED(2) 인 외부 미디어 트랙이 1개 이상일 때만 true**. 상태를 못 읽는 제한 환경에서는 미디어 트랙 존재 + `isMusicActive()==true` 일 때만 true 로 폴백. ③ `AudioManager.AudioPlaybackCallback`(API 26+)을 `init()` 에서 등록해 재생 시작/일시정지 전환에 1초 폴링보다 즉시 반응하고 `release()` 에서 `unregisterAudioPlaybackCallback` 으로 반드시 해제한다. 1초 폴링은 백업으로 유지.
> - **🎵 배지 탭 수동 안전망 — 설정 토글 없이 자동 유지(`#43565` 원칙)** — 상태 배지 `#mediaBadge`(`🎵 미디어 재생 중 · 질문 대기 멈춤`)를 탭/Enter 하면 **이번 재생 세션 동안만** 듣기를 계속하는 `state.mediaOverride` 토글(`toggleMediaOverride`). 배지가 `🎵 미디어 재생 중 · 듣는 중 (탭하면 다시 멈춤)` 로 바뀌고 `WhisperNative.setMediaGuard(false)` 로 네이티브 일시정지를 풀며, 마이크 질문도 정상 처리된다(`isMediaGuardPaused`). 다시 탭하면 멈춤 복귀. **미디어가 멈췄다가 새로 재생되거나(active 상태 전환) 모드를 바꾸면 수동 예외를 지우고 자동 보호로 복귀**한다. ⚙️ 설정에는 미디어 토글을 두지 않는다.
> - 도움말에 `🎵 미디어 재생 정밀 감지 · 배지 탭 안전망 (v1.3.2)` 항목 추가. 버전 표기 `APP_VERSION_FALLBACK {code:22,name:'1.3.2'}` · `지금 버전 v1.3.2 · 빌드 22` · `웹 v3.2 / 앱 1.3.2`. 테스트 훅 `isMediaGuardPaused`·`toggleMediaOverride`·`isMediaOverrideActive`.
> - 테스트: JUnit/Robolectric **234개**(+11: `MediaPlaybackDetectorTest` 9 신규 · `ExternalMediaGuardTest` 6→7 · `NativeBridgeContractTest` +1) · `verify_web_bridge.py` **588/588**(+15 `[R]`) · `test_whisper.py` **664/664**(+17, `[28] v1.3.2`) · 라이브 스모크 **41/41**(+1).

> **v1.3.1 (2026-12-20) — ▶️ 유튜브·🔎 웹 검색 즉시 열기 · 미루는 말 금지 안전망 · 🔗 grounding 실제 링크 우선 실행 · 🎵 미디어 재생 중 질문 오인 방지**
> - 정석호 님 지적(`#43510`: "찾아준다고 하고 오리무중")과 추가 지시(`#43543` "링크를 찾아서 보여주고 실행까지는 안돼나?", `#43554` "유튜브나 mp3 동영상 플레이를 질문으로 오해하지 않도록", `#43565` "설정에 넣지 말고 자동")을 반영했다. `versionCode 21 · versionName 1.3.1`.
> - **▶️ 유튜브 검색/재생 · 🔎 웹 검색 즉시 실행 (`open_youtube`, `open_web_search`)** — ① 로컬 파서(`parseYoutubeSearch`·`parseWebSearch` → `parseAppCommand`)가 **"유튜브에서 ~ 찾아줘/틀어줘/열어줘/검색해줘"**, **"~ 유튜브 검색"**, **"구글에서 ~ 검색해줘"**, **"유튜브 틀어줘"** 같은 표현을 즉시 감지해 유튜브/구글 검색 화면을 바로 연다(`https://www.youtube.com/results?search_query=…` · `https://www.google.com/search?q=…`). ② 답변 카드에는 **`▶️ 유튜브에서 바로 보기`** / `🔎 구글에서 검색 결과 보기` 링크 버튼(`a.act-link`)이 붙고, 카드 안 `https://…` URL은 클릭 가능한 링크(`a.act-url`)로 렌더링된다(귀 TTS 에서는 URL 제거). ③ 네이티브 `AppIntents.youtubeSearchIntent`·`webSearchIntent`(표준 https `ACTION_VIEW`, 유튜브 앱이 있으면 앱으로 없으면 브라우저로) + `WhisperBridge.openYoutubeSearch(query)`·`openWebSearch(query)`(@JavascriptInterface, JSON `{ok,url,query,via}` 반환), 링크 클릭은 `openExternalUrl(url)`. ④ Gemini `app_action` 은 평탄형 `{"app_action":"open_youtube","value":"검색어"}` 과 중첩형 `{"app_action":{"type":"open_youtube","query":"검색어"}}` 를 모두 지원(`findJsonObjectSpans` 균형 스캐너).
> - **"잠시만 기다려 주세요" 빈말 원천 금지 (`buildQASystemPrompt`)** — `[즉시 실행 — 미루는 말 금지]` 지침 추가: "너는 백그라운드에서 나중에 이어서 답할 수 없다. 절대 '잠시만 기다려 주세요', '찾아드릴게요', '열어드릴게요' 같은 미루는 말만 하고 끝내지 마라." 유튜브·노래·영상 요청엔 반드시 `{"app_action":{"type":"open_youtube","query":"검색어"}}` 를 붙이고 "유튜브에서 '검색어' 검색 화면을 바로 열었어요."처럼 과거형·완료형으로 답하게 하며, 일반 정보·날씨·뉴스는 검색 결과로 바로 답하거나 `open_web_search` 를 붙이게 한다.
> - **안전망 (`detectSearchPromise`)** — Gemini가 app_action 없이 "유튜브에서 바로 찾아드릴게요. 잠시만 기다려 주세요!"·"제가 유튜브 링크를 바로 열어드릴 테니까 조금만 기다려 보세요." 같은 미루는 말만 해도, 응답+질문 문맥에서 검색어를 뽑아(`inferSearchQuery`, 직전 AI 대화 기록 포함) 유튜브/웹 검색을 실제로 열고 카드에 링크 버튼을 붙인다. "그 노래 유튜브에서 찾아줘"처럼 대명사만 말해도 직전 검색어로 이어 찾는다.
> - **🔗 groundingMetadata 실제 링크 우선 실행 (`extractGroundingLinks`·`pickActualLink`·`openActualLink`)** — Gemini google_search 응답 JSON 의 **`candidates[0].groundingMetadata.groundingChunks`** 에 실제 `youtube.com/watch?v=…`·`youtu.be/…` 영상 URL(또는 요청한 웹페이지의 실제 URL)이 있으면, 단순 검색 결과 페이지 대신 **그 실제 링크를 카드 버튼(`▶️ 바로 보기` · 웹은 `🔎 바로 보기`)에 넣고 `openExternalUrl` 로 즉시 실행**한다. 실제 영상 URL이 없을 때만 `youtube.com/results?search_query=…` 로 폴백. 유튜브·노래·영상 요청이면 app_action·미루는 말이 없어도 grounding 에 실제 영상이 있을 때 자동으로 연다.
> - **🎵 외부 미디어(유튜브·MP3·동영상) 재생 중 질문 오인 방지 — 설정 토글 없이 항상 자동** — `WhisperBridge` 가 **1초마다 `AudioManager.isMusicActive()` 를 폴링**해(우리 앱 TTS `isOurTtsSpeaking()`·종료 1.5초 꼬리는 제외) 다른 앱 미디어가 재생 중일 때만 `isExternalMediaActive=true` 로 판정하고 상태가 바뀌면 `window.__whisperNativeOnMediaActive(true/false)` 로 JS 에 알린다. `WhisperNative.isExternalMediaActive()`·`setMediaGuard(enabled)` 브릿지 추가. **🎧 AI 비서·🔄 자동 모드**에서 외부 미디어가 재생 중이면 네이티브 인식기를 잠시 멈추고(`SpeechBridge.pauseForMedia`), 마이크 발화가 들어와도 질문·AI 답변·TTS 없이 조용히 무시하며(`shouldPauseListeningForMedia` · `__mediaSkipLog`), 상태 배지 **`🎵 미디어 재생 중 · 질문 대기 멈춤`**(`#mediaBadge`)를 띄운다. 미디어가 멈추면 **800ms 뒤 자동 재개**(`resumeAfterMedia`). 📝 메모 모드(회의·강의 녹음)는 그대로 녹음하고 🌐 번역 모드도 그대로 동작하며, **하단 텍스트 입력(`#mainTextInput`)** 은 미디어 재생 중에도 정상 처리된다. ⚙️ 설정에는 관련 토글을 두지 않는다(자동 전용).
> - 도움말에 `▶️ 유튜브 · 웹 검색 바로 열기 (v1.3.1)` 항목 추가. 버전 표기 `APP_VERSION_FALLBACK {code:21,name:'1.3.1'}` · `지금 버전 v1.3.1 · 빌드 21` · `웹 v3.2 / 앱 1.3.1`. 브릿지 메서드 +3(`isExternalMediaActive`·`setMediaGuard`·기존 +3 `openYoutubeSearch`·`openWebSearch` 등). 테스트 훅 `__searchLog`·`__mediaLog`·`__mediaSkipLog` · `getSearchLog`·`getMediaLog`·`getMediaSkipLog`.
> - 테스트: JUnit/Robolectric **223개**(+16: `AppIntentsTest` 9 신규 · `ExternalMediaGuardTest` 6 신규 · `NativeBridgeContractTest` +1) · `verify_web_bridge.py` **573/573**(+18 `[P]` +18 `[Q]`) · `test_whisper.py` **647/647**(+30, `[27] v1.3.1`) · 라이브 스모크 **40/40**(+1).
>
> **v1.3.0 (2026-12-20) — 피클 핵심 5종 기능 탑재 (무료 · 기기+Gemini)**

> **v1.3.0 (2026-12-20) — 피클 핵심 5종 기능 탑재 (무료 · 기기+Gemini)**
> - 정석호 님이 2026-12-20 12:00~12:04경 선택·확정한 피클 핵심 기능 5종을 이어폰 AI 비서에 넣었다.
> - **① 🧠 나에 대한 장기 기억 (`내 기억 저장소`)** — “기억해 둬: 내 차는 파란색 쏘렌토야”·“아들 생일이 4월 5일인 거 기억해”처럼 말하거나 적으면 `localStorage` `whisper-long-memories`(최대 100건)에 저장하고, “내 기억 뭐 있어?”·“쏘렌토 기억 지워줘”도 말로 돼요(Gemini `app_action` `save_memory`/`delete_memory`도 지원). 저장된 기억은 매 Gemini 요청 시스템 프롬프트에 **`[사용자 장기 기억]`**으로 자동 주입되고, ⚙️ 설정 › 🧠 내 기억 저장소(모달 `#memoryModal`)에서 직접 추가·수정·삭제·전체 복사할 수 있다.
> - **② ⏰ 말로 알림 · 타이머 예약** — “30분 뒤에 약 먹으라고 알려줘”·“10분 타이머 맞춰줘”·“내일 아침 7시 알람 맞춰줘”·“오후 3시 30분에 회의 알려줘”를 인식(`parseAlarmCommand` + Gemini `app_action` `set_timer`/`set_alarm`/`set_reminder`). 안드로이드 앱은 `WhisperNative.setSystemTimer`(`AlarmClock.ACTION_SET_TIMER` · `EXTRA_SKIP_UI=true`)·`setSystemAlarm`(`ACTION_SET_ALARM`)로 폰 시계 앱에 등록하고, 동시에 `WhisperNative.scheduleReminder`(AlarmManager → `ReminderReceiver` 알림+TTS, 시각이 되면 화면 카드·토스트·TTS “⏰ …”)로 앱에서도 제 시간에 알려 줘요. 웹은 인앱 타이머 + Web Notification 폴백.
> - **③ 📞 말로 전화 · 문자 · 길찾기 (주소록 `READ_CONTACTS` 연동 확정)** — “아내한테 전화 걸어줘”·“홍길동에게 전화해줘”·“아내한테 5분 늦는다고 문자 보내줘”·“구로역 길찾기 켜줘”·“부천역 카카오내비”. 폰 주소록(`ContactsContract.CommonDataKinds.Phone` · `ContactHelper`)과 🧠 기억 저장소에서 이름으로 번호를 찾고(동명이인·여러 번호면 선택 카드), **위험한 `CALL_PHONE`·`SEND_SMS` 권한 없이** `Intent.ACTION_DIAL`(tel:)·`Intent.ACTION_SENDTO`(smsto: + `sms_body`)·`geo:0,0?q=` / 카카오내비 `nmap://search`로 번호·내용·목적지가 채워진 화면만 연다(자동 발신·발송 없음).
> - **④ 📸 사진 / 카메라 보고 답하기 (멀티모달 비전)** — 첫 화면 텍스트 입력 바(`#mainTextBar`) 왼쪽에 **`📷`(`#mainPhotoBtn`)** 버튼. 누르면 카메라 촬영·갤러리 선택(`<input type=file accept="image/*">` + WebView `onShowFileChooser` 카메라 캡처 인텐트 + `ImageProvider`) → 썸네일 미리보기(`#photoPreview`) → “이 우편물 주소 읽어줘”·“이 영수증 합계 얼마야?”처럼 물으면 **Gemini `inlineData`(base64 이미지) + `[첨부 사진]` 프롬프트**로 즉시 분석·답변하고 답변 카드에 썸네일을 붙인다.
> - **⑤ 📍 현재 위치 기반 주변 맛집 · 날씨 자동 검색** — `ACCESS_COARSE_LOCATION`/`ACCESS_FINE_LOCATION` 런타임 권한 허용 시 `WhisperNative.getCurrentLocation`(`LocationManager` 마지막 위치 + `Geocoder` 주소)으로 현재 동/구를 얻어 `buildQASystemPrompt`에 **현재 위치(주소·위도·경도)**로 자동 반영. “지금 여기 날씨 어때?”·“근처 맛집 찾아줘” 질문은 위치를 잠깐 기다려(`ensureLocation`) 그 기준으로 검색하고, 권한 거부 시 기존 **📍 기본 지역(부천)**으로 폴백. ⚙️ 설정 › AI 연결에 `📍 현재 위치 새로고침` 버튼 추가.
> - 도움말에 v1.3.0 항목 추가. 테스트 훅 `__memoryLog`·`__reminderLog`·`__contactLog`·`__locationLog`·`__photoLog`·`__visionLog` · `getMemoryLog()` 등.
> - 테스트: 웹 E2E 617/617(+39, `[26] v1.3.0`) · 앱 에셋 브릿지 535/535(+20, `[O] v1.3.0`) · JUnit/Robolectric 206개(+11) · 라이브 스모크 39/39(+1).
>
> **v1.2.3 (2026-12-20) — ⌨️ 메인 화면 상시 텍스트 입력 (마이크 없이도 질문·번역·메모)**
> - 정석호 님 요청(`#43424`: "텍스트입력도 가능하도록")으로, 숨어 있던 ⚙️ 설정 안 `#directInput` 대신 첫 화면 하단에 늘 보이는 한 줄 입력창을 넣었다.
> - **`#mainTextBar`(`#mainTextInput` + `#mainTextSend` ➤)** — `🎤 비서 시작`/`⏹️ 중지` 버튼 바로 위(스크롤되는 카드 영역과 분리된 `.dock` 안)에 다크 미니멀 톤으로 배치. 입력창·전송 버튼 모두 44px 이상 터치 영역, 390×844·360×740 가로 넘침 0, `enterkeyhint="send"` · Enter 키(한글 조합 중 Enter 제외)와 ➤ 클릭 둘 다 지원. 전송 뒤 입력칸을 비우고 포커스를 풀며 최신 결과(답변 카드·메모 패널)가 입력 바에 가리지 않게 부드럽게 스크롤한다.
> - **모드별 placeholder** — 🎧 AI 비서 `"💬 말 대신 글로 질문·지시해 보세요"` · 🔄 자동 `"💬 질문이나 번역할 문장을 입력하세요"` · 🌐 번역 `"💬 번역할 문장을 입력하세요"` · 📝 메모 `"📝 메모에 바로 기록할 내용을 입력하세요"` (`MAIN_INPUT_PLACEHOLDER` · `mainTextPlaceholder(mode)` · `updateAutoUI` 가 모드 버튼을 누를 때 즉시 갱신).
> - **마이크 OFF 상태에서도 즉시 동작 (`sendMainText` → `handleUtterance(t, 'mainText')`)** — ① 🎧 AI 비서면 Gemini(키 있음, 멀티턴·검색 그대로) 또는 기기·로컬 답변 + 카드 + 양쪽 귀(C) TTS, ② 🔄 자동이면 한국어는 경청·외국어는 자동 통역, ③ 🌐 번역이면 앱 ML Kit·웹 내장 사전 즉시 번역 + 카드 + L/R 귓속말, ④ 📝 메모면 AI·TTS 없이 메모 패널에 `[HH:MM:SS]` 와 함께 즉시 기록(문맥 보정·메모함·저장 그대로).
> - **마이크 켜진 채 텍스트 입력** — 답변 TTS 가 나가면 기존 스피커 모드 에코 가드(`ttsUntil` 재생·종료 후 1500ms 잔향 가드 + `isSelfEcho` 텍스트 유사도 필터)가 마이크 인식만 똑같이 막아 자기 답변을 다시 질문으로 알아듣지 않는다. 사용자가 직접 적어 보낸 글(`source='mainText'`)은 마이크 에코가 아니므로 답변 직후 3초 AI 쿨다운(`shouldBlockAnswerChain`)에 막히지 않게 `answerQuestion` 에서 예외(`isMainTextSource`)로 두었다(마이크 입력 경로는 그대로).
> - 기존 ⚙️ 설정 › 🧪 빠른 테스트의 `#directInput`·`#directJudge` 는 그대로 유지한다. 테스트 훅 `__mainTextLog`, `getMainTextLog()`, `sendMainText`, `mainTextPlaceholder`, `isMainTextSource`. 도움말에 `⌨️ 메인 텍스트 입력 (v1.2.3)` 항목 추가.
> - 테스트: 웹 E2E 578/578(+24, `[25] v1.2.3`) · 앱 에셋 브릿지 515/515(+15, `[N] v1.2.3`) · JUnit/Robolectric 195개(+1) · 라이브 스모크 38/38(+1).
>
> **v1.2.2 (2026-12-20) — ✨ 음성인식 단어·문맥 자동 보정 · 📖 나만의 단어 보정 사전**
> - 정석호 님 요청(`#43374`: "단어보정") + 실기기 메모 스크린샷 피드백(`#43387`: "바라봤느냐→알아봤느냐, 6시→역시")으로 음성인식(STT) 오인식을 문맥으로 고치는 기능을 넣었다.
> - **🧹 규칙 기반 보정 확장 (`normalizeSttKorean` · `STT_SAFE_RULES`)** — 시간·날짜 숫자의 뜻은 바꾸지 않고(6시·3.5 그대로) 붙여 쓴 시각·날짜(`6시30분`→`6시 30분`)와 뜻이 하나뿐인 표기 오류(`몇일`→`며칠`, `역활`→`역할`, `안되요`→`안 돼요`, `할께요`→`할게요`, `예기`→`얘기`(예기치 제외), `이예요`→`이에요`, `됬`→`됐` 등)와 문장부호 뒤 띄어쓰기를 안전하게 고친다. 일반 모드(🎧 AI 비서·🔄 자동·🌐 번역)는 입력 확정 시 이 보정본으로 진행한다.
> - **📝 메모 모드 실시간 무음 문맥 보정 (`proofreadMemoLineWithGemini`)** — AI 키가 있으면 문장이 추가될 때마다 직전 2~3문장 문맥과 사용자 사전을 힌트로 넘겨 백그라운드의 가벼운 Gemini 호출로 발음이 비슷해 잘못 들린 단어·숫자·동음이의어·띄어쓰기만 보정한다(**“바라봤느냐”↔“알아봤느냐”, “6시”↔“역시”** 같은 예시를 프롬프트에 명시). **TTS 0 · 카드 0 · 번역 0 · UI 블로킹 0**으로 해당 `memoLines` 항목을 즉시 갱신하고 원문은 `orig`에 보관하며, 화면에는 ✨ 표시(툴팁에 원문)가 붙는다.
> - **💾 저장 시 전체 대화 원문 보정 (`proofreadMemoTranscriptWithGemini`)** — `💾 메모·요약 저장` 때 AI 키가 있으면 `[요약]`과 병렬로 전체 대화를 문맥(인명·지명·전문용어·앞뒤 흐름)으로 일괄 교정해 **`[보정된 대화 원문]`** 과 **`[보정 전 원문]`** 을 함께 `📁 저장된 메모함`·`Download/memo_YYYYMMDD_HHMM.txt`에 저장한다. AI 키가 없거나 꺼져 있으면 `normalizeSttKorean` 보정본만 저장한다.
> - **🎧 AI 비서 질문 카드 `corrected_query`** — Gemini가 답변 끝에 `{"corrected_query":"보정된 질문"}`을 붙이면 JSON은 화면·TTS에서 숨기고 화면의 사용자 질문 카드만 깔끔하게 고쳐 ✨ 단어 보정 배지를 단다.
> - **⚙️ 설정 › ✨ 음성인식 단어 자동 보정(기본 ON)** 토글 + **📖 나만의 단어 보정 사전** — `잘못 인식된 말 → 바른 말`(예: `바라봤느냐 → 알아봤느냐`)을 직접 추가·삭제(`localStorage` `whisper-word-fixes`)하면 즉시 치환되고 Gemini 보정 프롬프트에도 힌트로 전달된다. 기본 규칙은 `6시`처럼 실제 시간으로도 쓰이는 말을 강제 치환하지 않는다(토글 OFF 시 모든 보정 없이 원문 유지).
> - 테스트: 웹 E2E 554/554 · 앱 에셋 브릿지 500/500 · JUnit/Robolectric 194개 · 라이브 스모크 37/37.
>
> **v1.2.1 (2026-12-20) — 🔄 한투 방식 인앱 직접 다운로드·설치**
> - 정석호 님 요청(`#43337`: "업데이트 구글드라이브 말고 한투방식으로해줘")으로 업데이트를 한투 앱(`AppUpdater`·`ApkFileProvider`)과 같은 방식으로 바꿨다.
> - ⚙️ 설정 › 🔄 앱 업데이트의 **`⬇️ 바로 업데이트`** 버튼(구 `⬇️ 새 버전 내려받기`)이나 헤더 `🆕 새 버전` 배지에서 누르면 외부 브라우저로 나가지 않고 **`WhisperNative.startInAppUpdate(url, md5)`** 가 실행된다 — 앱 안에서 APK를 직접 HTTP 다운로드(네이티브 `ProgressDialog` + 설정 화면 진행률 `%`, `__whisperNativeOnUpdateProgress(pct, phase, message)`)하고, 크기·`PK` ZIP 헤더·MD5를 검증한 뒤 `FileProvider`(`kr.jung.whispercoach.fileprovider`) URI + `Intent.ACTION_VIEW`(`application/vnd.android.package-archive`)로 설치 화면까지 바로 연다.
> - 버전 파일·APK 주소는 바이러스 검사 HTML 페이지 없이 바이너리가 바로 오는 **`https://drive.usercontent.google.com/download?id=...&export=download&confirm=t`** 를 쓰고(대체 `uc?export=download`), 응답이 HTML이거나 잘렸거나 MD5가 다르면 즉시 거부한다.
> - 안드로이드에서 `출처를 알 수 없는 앱 설치`가 꺼져 있으면 **한 번만** 켜도록 안내하고, 설정에서 돌아오면 밀려 둔 내려받기를 자동으로 이어서 시작한다. 앱을 열 때 하루 한 번 조용히 확인해 새 버전이 있으면 `[나중에]`/`[바로 업데이트]` 창도 띄운다.
> - 일반 웹 브라우저에서 열었을 때만 기존처럼 드라이브 다운로드 링크를 새 창으로 연다(폴백).
> - 테스트: 웹 E2E 529/529 · 앱 에셋 브릿지 481/481 · JUnit/Robolectric 194개 · 라이브 스모크 36/36.
>
> **v1.2.0 (2026-12-20) — 📝 메모 모드 · 🔋 상시 대기 안내**
> - 첫 화면 모드 버튼 4단: `🎧 AI 비서` / `🔄 자동` / `🌐 번역` / **`📝 메모`** (⚙️ 설정 › 동작 방식에도 메모 추가).
> - **📝 메모 모드**: AI 답변·번역·코치·TTS 없이 **완전 무음 경청**하며 모든 발화를 `[HH:MM:SS]`와 함께 실시간 기록(`🔴 메모 녹취 중 · N문장`). **`💾 메모·요약 저장`**(또는 말로 `메모 모드 켜 줘`·`메모 시작`·`메모 저장해 줘`·`메모 끝내 줘`/다른 모드로 나갈 때 자동 저장)으로 **원문+요약**(AI 키 있으면 Gemini 3~5줄 요약+할 일, 없으면 0원 키워드·문장 요약)을 **📁 저장된 메모함**(localStorage 영구 보관)과 **Download/memo_YYYYMMDD_HHMM.txt**(앱 `WhisperNative.saveGeneratedFile`, 웹 Blob 다운로드)에 저장하고 양쪽 귀(C)로 “대화 N문장과 요약을 메모함과 다운로드 폴더에 저장했어요.” 안내.
> - **🔋 상시 대기**: ⚙️ 설정 › 🔋 상시 대기 카드 — 앱에서 배터리 최적화 예외 여부 확인·`⚡ 배터리 절전 예외 허용`(위험 권한 없이 일반 설정 화면 열기), 알림 `⏹️ 대기 종료` 안내.
> - 테스트: 웹 E2E 529/529 · 앱 에셋 브릿지 476/476 · JUnit/Robolectric 181개 · 라이브 스모크 35/35.

> **v1.1.1 (2026-12-19) — Play 프로텍트 통과**
> - 구글 Play 프로텍트 사이드로딩 차단("기기 보호를 위해 앱 차단됨 — 민감한 정보에 대한 액세스 권한 요청")을 일으키던 **알림 접근(`NotificationListenerService`)을 완전히 제거**했다(앱 `versionCode 7`).
> - ⚙️ 설정에서 `💬 카톡·문자 음성 비서` 섹션(알림 접근 허용·자동 읽어주기) 제거. ❓ 도움말에는 카톡 알림 1줄 팁만 — **갤럭시 웨어러블 앱 › 이어버드 설정 › 알림 읽어주기**를 켜면 버즈에서 바로 들을 수 있다.
> - 음성 명령은 **`📝 음성 메모`(`"메모해줘 …"` / `"기억해줘 …"` / `"노트 …"`)**만 유지. `"답장해줘 …"`·`"방금 카톡 읽어줘"` 명령은 없어졌다(일반 번역으로 흘러간다).
> - 나머지(귀 채널 R 내 귀/L 상대방 목소리 · 항상 대기·통화 중 일시정지 · 실시간 문장 확정 · 💡 대화 코치 · 📋 대화 요약 · 📝 음성 메모)는 그대로.
>
> **v1.1.0 (2026-12-19) 추가**
> - 🎧 **귀 채널 기본값**: **오른쪽(R) = 내 귀(아르미 귓속말·💡 코치·카톡/문자 안내·시스템 안내)**, **왼쪽(L) = 상대방 목소리(실시간 번역)**. ⚙️ 설정 › **귓속말 귀**(오른쪽 기본/왼쪽/양쪽)에서 변경, `localStorage.whisper-coach-settings.whisperEar`.
> - 💬 **카톡·문자 음성 비서**(앱 전용): `"답장해줘 …"`, `"카톡 답장 …"`, `"문자 답장 …"`, `"[이름]한테 답장 …"`, `"방금 카톡 읽어줘"` → 외국어 번역을 건너뛰고 명령 실행(앱은 NotificationListenerService+RemoteInput, 웹은 앱 전용 안내 카드).
> - 📝 **음성 메모**: `"메모해줘 …"`, `"메모 저장 …"`, `"노트 …"`, `"기억해줘 …"` → 타임스탬프와 함께 localStorage 저장 + 메인 결과 카드 + "메모 저장했어요" 귓속말. ⚙️ 설정 › 📝 음성 메모 목록(보기/복사/삭제/.txt 저장).
> - 💡 **대화 코치**(⚙️ 설정에서 ON/OFF, 기본 ON): 한국어 대화에서 질문·금액/할인 계산·계약·사기 주의·우체국 요금·일정 등을 0원 오프라인 엔진이 감지해 귓속말(R) + 💡 칩. 선택형 AI 키(기본 꺼짐) 연결 시 자유 AI 답변까지.
> - 📋 **대화 요약**: 발화에서 ① 주요 주제 ② 약속·금액·날짜 ③ 할 일 ④ 저장된 메모·카톡 답장을 자동 정리. `⏹️ 통역 중지` · 헤더 📋 버튼 · ⚙️ 설정 › 📋 대화 요약에서 확인(복사/.txt 저장).
> - 🗣️ 동시통역 호흡: 발화 직후 200~250ms(220ms) 호흡 간격, 기호·괄호·중복 공백·숫자 쉼표 정리(`polishSpoken`), 코치 귓속말은 번역 귓속말 뒤에 이어 말하기.
> - 📞 통화 중 자동 일시정지 / 종료 후 자동 재개, 🎧 항상 대기 Foreground Service(앱).

폰에서 블루투스 이어폰을 끼고 바로 쓰는 **번역 전용** 모바일 웹 통역기.
번역 사전·언어 감지가 모두 기기 안에 있어 **외부 서버 전송 0 · 0원**으로 동작한다.
(사기 방패·흥정 코치·자유 AI 비서·회의 경청·우체국 요금 안내·일일보고서는 2026-12-19 제거)

- 라이브: https://cwclab1-eng.github.io/games/whisper/
- 단독 실행본: `documents/실시간_AI_귓속말_코치.html` (`python3 work/gh_games/_tests/build_whisper_standalone.py`)
- 안드로이드 앱: `work/whisper_apk/` → `documents/실시간_AI_귓속말_코치.apk` (**1.3.3**, versionCode 23)
- 게임 포털 카드 목록에는 넣지 않는다(유틸리티).
- 테스트: `python3 work/gh_games/_tests/test_whisper.py` 676/676 (라이브 스모크 42/42: `--live`) · 앱 에셋 브릿지 검증 `python3 work/whisper_apk/tools/verify_web_bridge.py` 610/610 · JUnit/Robolectric 251/251

## 화면 구성 (단일 화면)
- 상단 타이틀 `🎧 이어폰 AI 비서` + 출력 배지 + 모드 버튼 4단(`🎧 AI 비서` / `🔄 자동` / `🌐 번역` / `📝 메모`)
- 하단 `.dock`: **⌨️ 메인 텍스트 입력 바**(v1.2.3 `#mainTextInput` + `➤` `#mainTextSend`, 모드별 placeholder) → `🎤 비서 시작`/`⏹️ 중지` 버튼 → 상태 한 줄
- **🎧 듀얼 이어폰 L/R 양방향 통역** 패널
  - `듀얼 사용 (L: 내 귀 한국어 / R: 상대 귀 외국어)` 체크(기본 ON, 끄면 외국어→한국어 단방향)
  - 상대방 언어 `🔄 자동 감지`(한/영/일/중 스크립트 자동 판별 · 마지막 상대 언어 기억) + 영어/일본어/중국어 수동 고정
  - 마이크로 듣는 쪽 `🔄 자동` / `🗣️ 내 쪽 L` / `👂 상대 쪽 R`
  - 내 귀(L) · 상대 귀(R) 상자에 마지막 번역 표시, 자동 기억 배지
- 번역 음량(0.2~1.0) · 말하기 속도(0.9~1.4배) 슬라이더 (`localStorage` `whisper-coach-settings`)
- 큰 글씨 실시간 번역 카드(원문 → 번역문 · 🔊 다시 듣기 · 📋 복사) · 통역 타임라인
- 직접 문장 입력 테스트 + `🎧 양방향 자동 통역 테스트`(7발화: 한→영, 일→한(기억), 한→일, 중→한(기억), 한→중, 영→한(기억), 한→영)
- APK 전용 `🧩 오프라인 번역 언어팩` 패널은 앱 에셋 스크립트(`whisper-native-bridge.js`)가 붙인다

## 번역 엔진 (오프라인 사전)
- **한국어 → 상대 언어(영/일/중)**: `KO_PHRASES` 36개 구문 + `KO_WORDS` 46개 단어
- **외국어 → 한국어**: 영어 `EN_PHRASES`/`EN_WORDS`/`EN_STOP`, 일본어 `JA_KO_PHRASES`/`JA_WORDS`, 중국어 `ZH_KO_PHRASES`/`ZH_WORDS`
- **자동 언어 기억**: 상대가 말한 언어(ja/zh/en)를 `state.dual.autoTargetLang` 에 기억 → 다음 내 한국어를 그 언어로
- L/R 채널 안내음: Web Audio `StereoPanner`(L 660Hz −1 · R 880Hz +1). 웹의 TTS는 좌우 패닝이 안 돼 기기 스피커로 나가고, **APK에서는 실제 TTS를 L/R 채널로 분리 출력**한다.
- **통역 중에는 안내 비프음을 울리지 않는다** — `dualPing` 은 `state.listening` 이면 무음이고, 사용자가 직접 누르는 `🔊 이어폰 L/R 테스트` 버튼(`force=true`)만 예외다. (APK는 SpeechRecognizer 시스템 비프음도 `SpeechAudioMuter` 로 음소거한다 — `work/whisper_apk/README.md` 2-1 참고)
- TTS 재생 중(+종료 500ms) 마이크 인식 무시(에코 방지)
