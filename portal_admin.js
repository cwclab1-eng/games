/* =============================================================================
   gameZONE — 🛡️ 관리자 (portal_admin.js)
   -----------------------------------------------------------------------------
   정석호 님 전용 관리자 기능. 포털(index.html)과 모든 게임 페이지가 함께 쓴다.

   · 로그인        암호는 SHA-256 해시로만 비교한다(소스에 평문 없음).
                   한 번 로그인하면 localStorage 에 남아 새로고침·게임 이동·재접속에도
                   유지되고, [관리자 로그아웃] 을 눌러야 풀린다.
   · 게임별 배경   관리자가 게임을 골라 사진을 올리고
                   적용 대상(나에게 = 이 기기 IndexedDB / 모두에게 = 공용 보존 메시지)
                   공개 등급(일반용 / 성인용)을 골라 적용한다.
   · 일반용/성인용 일반 사용자에게는 일반용만 보이고, 성인용은 관리자에게만 보인다.
                   게임 하나를 통째로 '성인용'으로 지정하면 일반 사용자에게는
                   포털 카드가 숨고 주소로 들어와도 안내 화면이 뜬다.
   · 이미지 셋     게임마다 만들어 둔 그림 묶음(🌿 일반용 / 🌙 성인용)을 관리자가
                   한 번에 골라 [이 게임]/[셋 있는 게임 모두]에 적용한다.
                   셋 그림은 저장소 파일(portal_sets/)이고, 주고받는 것은 작은 설정 메시지뿐이다.
                   성인용 셋은 관리자·성인입장 권한자에게만 보이고, 개별 슬롯 그림이 셋보다 우선한다.
   · 게임 안 적용 CustomBG(내 사진 배경)를 감싸서, 이 기기 사진이 없으면
                   관리자가 정한 배경을 쓴다. CustomBG 가 없는 게임은 페이지 배경으로.
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.PortalAdmin) return;

  var DOC = document;
  var ADMIN_HASH = '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296';
  var ADMIN_NICK = '석호';      /* 관리자는 이 닉네임으로 로그인한 사람만 — 암호와 함께 확인한다 */
  var SESS_KEY = 'gamezone.admin.v2';
  var CFG_TOPIC = 'gamezone/v1/cwclab1/cfg';
  var BG_TOPIC = 'gamezone/v1/cwclab1/bg/';          /* + <게임 id> */
  var IMG_TOPIC = 'gamezone/v1/cwclab1/img/';        /* + <게임 id>/<슬롯 id> — 배경 말고 다른 그림 */
  var PERM_TOPIC = 'gamezone/v1/cwclab1/perm';       /* 닉네임별 권한(성인입장·이미지변경·차단) */
  var NS = '';
  try {
    var nsm = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search);
    if (nsm) NS = '-' + nsm[1].toLowerCase();
    if (NS) { try { sessionStorage.setItem('gz.ns', NS); } catch (e) {} }
    else { try { NS = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS = ''; } }
  } catch (e) { NS = ''; }
  if (NS) { CFG_TOPIC += NS; BG_TOPIC = 'gamezone/v1/cwclab1/bg' + NS + '/'; IMG_TOPIC = 'gamezone/v1/cwclab1/img' + NS + '/'; PERM_TOPIC += NS; }
  var DEV_DB = 'gz_admin_bg_v2', DEV_VER = 2;
  var ST_DEV = 'bg', ST_SHARED = 'shared', ST_IMG = 'img', ST_IMGC = 'imgshared';
  var MAX_LIST = 6;                                   /* 게임별로 보관하는 배경 수 */
  var MAX_SIDE = 1000, QUALITY = 0.72;

  var GAMES = [
    { id: 'strike1945', name: '한판 1945', icon: '✈️', bg: 'cbg' },
    { id: 'matgo', name: '한판 맞고', icon: '🎴', bg: 'cbg' },
    { id: 'poker7', name: '한판 7포커', icon: '🃏', bg: 'cbg' },
    { id: 'slot777', name: '한판 777 슬롯', icon: '🎰', bg: 'cbg' },
    { id: 'block-duel', name: '블록 듀얼', icon: '🧱', bg: 'body' },
    { id: 'match3', name: 'Match3 낙하형', icon: '💎', bg: 'cbg' },
    { id: 'match3-swap', name: 'Match3 스왑형', icon: '💠', bg: 'cbg' },
    { id: 'jigsaw', name: '한판 직소', icon: '🧩', bg: 'body' },
    { id: 'ladder', name: '한판 사다리', icon: '🪜', bg: 'body' },
    { id: 'janggi', name: '한판 장기', icon: '♟️', bg: 'body' },
    { id: 'letter', name: '한판 편지지', icon: '💌', bg: 'portal' },
    { id: 'shanghai', name: '한판 상하이', icon: '🀄', bg: 'cbg' },
    { id: 'land', name: '한판 땅따먹기', icon: '🗺️', bg: 'portal' }
  ];
  var GAME = {};
  GAMES.forEach(function (g) { GAME[g.id] = g; });

  var CFG = root.GZ_CFG || {};
  var PAGE_GAME = '';
  /* 어느 게임 페이지인가 — ① GZ_CFG.game 을 먼저 보고(ui 값과 상관없이),
     ② 없으면 주소 경로의 조각을 뒤에서부터 본다.
        (/games/slot777/ 처럼 앞에 /games/ 가 붙은 GitHub Pages 주소도 찾기 위해
         2026-12-24 고침 — letter 처럼 GZ_CFG.ui='app' 이 남은 페이지가 포털로 잘못 잡히던 문제) */
  if (CFG.game && GAME[CFG.game]) PAGE_GAME = CFG.game;
  if (!PAGE_GAME) {
    var segs = String(location.pathname || '').toLowerCase().split('/');
    for (var si = segs.length - 1; si >= 0; si--) {
      var sg = segs[si].replace(/\.[a-z0-9]+$/, '');
      if (sg && GAME[sg]) { PAGE_GAME = sg; break; }
    }
  }
  var IS_PORTAL = !PAGE_GAME;

  /* ── 게임별 이미지 슬롯 (배경 말고 다른 그림) ─────────────────
     슬롯 id 규칙 — 게임 페이지의 window.PA_APPLY_IMG(map) 이 이 이름으로 실제 그림을 바꾼다.
       matgo   back / card:<카드 id> / bg:<번호>
       poker7  deck(카드 시트) / back(카드 뒷면) / bg:<번호>
       slot777 sym:<심볼> / bg:<번호>
       match3  gem:<1~5> / bg:<1~20>
       match3-swap gem:<1~5> / bg:<1~60>
       jigsaw  pic:<1~10>
       letter  design:<디자인 id>
       ladder  board
       block-duel block:<I|O|T|S|Z|J|L>
       strike1945 boss:<보스 id>(정상) / dmg:<보스 id>(파괴 후)
       shanghai bg:<1~12>(스테이지 배경)
       land    art:<1~10>(스테이지 숨은 그림) */
  var IMG_SLOTS = (function () {
    function rng(a, b) { var o = []; for (var i = a; i <= b; i++) o.push(i); return o; }
    var MATGO_CARDS = ["1-gwang-0", "1-tti-1", "1-pi-2", "1-pi-3", "2-yeol-0", "2-tti-1", "2-pi-2", "2-pi-3", "3-gwang-0", "3-tti-1", "3-pi-2", "3-pi-3", "4-yeol-0", "4-tti-1", "4-pi-2", "4-pi-3", "5-yeol-0", "5-tti-1", "5-pi-2", "5-pi-3", "6-yeol-0", "6-tti-1", "6-pi-2", "6-pi-3", "7-yeol-0", "7-tti-1", "7-pi-2", "7-pi-3", "8-gwang-0", "8-yeol-1", "8-pi-2", "8-pi-3", "9-yeol-0", "9-tti-1", "9-pi-2", "9-pi-3", "10-yeol-0", "10-tti-1", "10-pi-2", "10-pi-3", "11-gwang-0", "11-ssang-3", "11-pi-1", "11-pi-2", "12-gwang-0", "12-yeol-1", "12-tti-2", "12-ssang-3", "11-ssang-b1", "12-ssang-b3", "11-ssang-b2", "12-ssang-b4"];
    var MATGO_KIND = { gwang: '광', yeol: '열끗', tti: '띠', pi: '피', ssang: '쌍피' };
    function matgoName(id) {
      var p = String(id).split('-'), n = p[0], k = MATGO_KIND[p[1]] || p[1];
      if (p[1] === 'ssang' && p[2] && p[2].charAt(0) === 'b') return '보너스 쌍피 ' + p[2].slice(1);
      return n + '월 ' + k;
    }
    var SLOT777_BG = [[1, "밤의 스카이라인 라운지"], [2, "창가의 늦은 밤"], [3, "위스키와 연기"], [4, "황금빛 바 카운터"], [5, "커튼 너머 무대"], [6, "마리나의 등불"], [7, "카지노 칩"], [8, "벽난로 라운지"], [9, "붉은 캐노피 침실"], [10, "도시의 위스키"], [11, "샴페인 잔과 장갑"], [12, "색소폰의 밤"], [13, "테라스 스카이라인"], [14, "네온 복도"], [15, "레드 벨벳 라운지"], [16, "촛불과 와인"], [17, "소파와 도시"], [18, "붉은 셰이즈"], [19, "골드 바"], [20, "피아노와 마티니"], [21, "샹들리에 홀"], [22, "비 오는 골목"], [23, "카드와 샴페인"], [24, "라운지 체어"], [25, "바의 남자"], [26, "밤의 테라스"], [27, "샴페인 타워"], [28, "그린 테이블"], [29, "골드 바 II"], [30, "달빛 코스모스 정원"], [31, "꽃밭의 크림 고양이"], [32, "달빛 정원의 소녀"], [33, "퍼플 라운지"], [34, "한복 소녀 · 가을 마당"], [35, "도서관의 오후"], [36, "정원 산책"], [37, "창가의 카페"], [38, "마루의 고양이"], [39, "코스모스와 고양이"], [40, "꽃바구니 아기 고양이"], [41, "담장 위 고양이"], [42, "니트 위의 고양이들"], [43, "창가의 가을 고양이"], [44, "코스모스 언덕"], [45, "코스모스와 마을"], [46, "벤치와 코스모스"], [47, "강가의 코스모스"], [48, "우산 든 소녀 · 국화정원"], [49, "연못과 가을정원"], [50, "자전거 바구니 고양이"], [51, "노을 코스모스 들판"], [52, "억새와 코스모스 길"], [53, "코스모스 정원의 정자"], [54, "코스모스 속 고양이"], [55, "저녁 코스모스 고양이"], [56, "산과 코스모스"], [57, "언덕 위 나무"], [58, "바다와 코스모스"], [59, "달빛 코스모스"], [60, "비 온 뒤 코스모스"], [61, "마을 굴뚝 연기"], [62, "낮잠 자는 고양이"], [63, "부채 든 소녀 · 궁궐"], [64, "무릎 위 고양이"], [65, "꽃밭의 흰 고양이"], [66, "등불 코스모스 길"], [67, "낙엽 길의 소녀"], [68, "기와 위 고양이"], [69, "바람개비 코스모스"], [70, "겨울 니트 소녀"]];
    var LETTER = [["spring", "봄 · 벚꽃", "계절·자연"], ["summer", "여름 · 바다", "계절·자연"], ["autumn", "가을 · 단풍", "계절·자연"], ["winter", "겨울 · 눈 내리는 밤", "계절·자연"], ["snowforest", "겨울 · 눈 쌓인 숲", "계절·자연"], ["moonlight", "별밤 · 은하수", "계절·자연"], ["greenfield", "초록 들판", "계절·자연"], ["sunset", "노을 지는 하늘", "계절·자연"], ["lakeside", "고요한 호수", "계절·자연"], ["cosmos", "가을 · 코스모스", "계절·자연"], ["rose", "장미", "꽃·식물"], ["sunflower", "해바라기", "꽃·식물"], ["wildflower", "들꽃 꽃다발", "꽃·식물"], ["lavender", "라벤더", "꽃·식물"], ["babysbreath", "안개꽃", "꽃·식물"], ["eucalyptus", "유칼립투스", "꽃·식물"], ["tulip", "튤립", "꽃·식물"], ["hydrangea", "수국", "꽃·식물"], ["camellia", "동백꽃", "꽃·식물"], ["dryflower", "드라이플라워 액자", "축하·감사"], ["pastel_mint", "파스텔 민트", "축하·감사"], ["birthday", "생일 · 폭죽과 케이크", "축하·감사"], ["carnation", "카네이션", "축하·감사"], ["tea", "따뜻한 차 한 잔", "축하·감사"], ["wedding", "결혼 · 기념일", "축하·감사"], ["pass", "합격 · 응원", "축하·감사"], ["love", "사랑 · 하트", "축하·감사"], ["congrats", "졸업 · 승진", "축하·감사"], ["kraft", "크라프트 종이", "빈티지·노트"], ["goldfish", "연못 금붕어", "빈티지·노트"], ["strawberry", "딸기 크래프트", "빈티지·노트"], ["note", "줄노트", "빈티지·노트"], ["grid", "모눈노트", "빈티지·노트"], ["polaroid", "폴라로이드 엽서", "빈티지·노트"], ["typewriter", "타자기 빈티지", "빈티지·노트"], ["watercolor", "파스텔 수채화", "빈티지·노트"], ["linen", "린넨 천", "빈티지·노트"], ["hanji_texture", "한지 질감", "빈티지·노트"], ["parchment_wreath", "양피지 꽃 리스", "빈티지·노트"], ["ribbon_doodle", "리본 줄노트", "빈티지·노트"], ["clover_postcard", "우표 클로버 엽서", "빈티지·노트"], ["puppy", "강아지", "동물·일러스트"], ["cat", "고양이", "동물·일러스트"], ["squirrel", "다람쥐", "동물·일러스트"], ["rabbit", "토끼", "동물·일러스트"], ["bear", "곰돌이", "동물·일러스트"], ["chick", "병아리", "동물·일러스트"], ["bluesky_dino", "푸른 하늘 동화", "동물·일러스트"], ["hanji_sheep", "한지 새해 안부", "2027 연하장"], ["ny_sunrise", "해돋이", "2027 연하장"], ["ny_maedeup", "한복 매듭", "2027 연하장"], ["ny_bokjumeoni", "복주머니", "2027 연하장"], ["ny_magpie", "까치와 홍매", "2027 연하장"], ["ny_pine", "청솔", "2027 연하장"], ["ny_hanji", "붓글씨 한지", "2027 연하장"], ["ny_gold", "금빛 모던", "2027 연하장"], ["ny_pastel", "파스텔 복", "2027 연하장"], ["ny_family", "가족 세배", "2027 연하장"], ["ny_formal", "거래처 정중한 연하장", "2027 연하장"], ["anime_sakura", "애니 · 벚꽃 학원", "애니·웹툰"], ["anime_magic", "애니 · 별빛 마법진", "애니·웹툰"], ["anime_cyber", "애니 · 사이버펑크 네온", "애니·웹툰"], ["anime_citypop", "애니 · 90년대 시티팝", "애니·웹툰"], ["anime_chibi", "애니 · SD 치비", "애니·웹툰"], ["anime_shonen", "애니 · 열혈 소년만화", "애니·웹툰"], ["anime_sea", "애니 · 여름 바다", "애니·웹툰"], ["anime_cafe", "애니 · 카페 창가", "애니·웹툰"], ["drama_melo", "드라마 · 멜로 명대사", "드라마·영화"], ["drama_sageuk", "드라마 · 사극 달빛", "드라마·영화"], ["drama_noir", "드라마 · 누아르 빗밤", "드라마·영화"], ["drama_family", "드라마 · 가족 손글씨", "드라마·영화"], ["drama_thriller", "드라마 · 미스터리 포스터", "드라마·영화"], ["drama_film", "드라마 · 레트로 필름", "드라마·영화"], ["drama_office", "드라마 · 야근 사무실", "드라마·영화"], ["drama_autumn", "드라마 · 가을 멜로", "드라마·영화"], ["sport_soccer", "스포츠 · 축구 경기장", "스포츠·응원"], ["sport_baseball", "스포츠 · 야구 야간경기", "스포츠·응원"], ["sport_basketball", "스포츠 · 농구 코트", "스포츠·응원"], ["sport_golf", "스포츠 · 골프 그린", "스포츠·응원"], ["sport_run", "스포츠 · 마라톤 완주", "스포츠·응원"], ["sport_gym", "스포츠 · 헬스 파이팅", "스포츠·응원"], ["sport_esports", "스포츠 · e스포츠", "스포츠·응원"], ["sport_volley", "스포츠 · 배구 코트", "스포츠·응원"]];
    var PK_BG = [13, 15, 17, 19, 22, 25, 29, 31, 35, 41, 44, 47, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138];
    var JIG = [[1, "아침 햇살의 모래사장"], [2, "노을빛 바다와 고양이"], [3, "하얀 등대의 해변"], [4, "조개 줍는 산책길"], [5, "코스모스 언덕 너머 바다"], [6, "파라솔 아래 티타임"], [7, "바위 웅덩이의 고양이"], [8, "코스모스 산책로"], [9, "푸른 시간의 등불"], [10, "바람 부는 연날리기"]];
    /* 한판 1945 — 40스테이지 보스 40명. 정상/파괴 후 그림을 따로 올린다. */
    var SB = [['sera', '수문장 세라'], ['sora', '타워 커맨더 소라'], ['mina', '드론라이더 미나'], ['yuri', '파수꾼 유리'], ['marina', '해룡 여왕 마리나'], ['chae', '대나무 수호자 채'], ['haneul', '궁수 하늘'], ['arin', '뱃사공 아린'], ['rin', '한옥 검희 린'], ['seol', '석가탑 수호녀 설'], ['yuna', '와이번 유나'], ['daon', '저격수 다온'], ['bora', '서퍼 보라'], ['iseul', '잠수부 이슬'], ['luna', '밤바다 여왕 루나'], ['gaon', '사냥꾼 가온'], ['siwon', '검객 시원'], ['narae', '무희 나래'], ['yeonhwa', '무녀 연화'], ['dohui', '수호신 도희'],
      ['hana', '해녀 하나'], ['seul', '등대지기 슬'], ['yul', '동백지기 율'], ['bomi', '다인 보미'], ['jiwon', '철로지기 지원'], ['hayan', '구조대원 하얀'], ['saeum', '관문지기 새움'], ['nabi', '연꽃 무희 나비'], ['mireu', '석탑지기 미르'], ['bada', '바다여왕 바다'], ['chorong', '층암지기 초롱'], ['gaeul', '설원기사 가을'], ['raon', '숲지기 라온'], ['byeol', '별빛사수 별'], ['garam', '화성 장수 가람'], ['danbi', '제단지기 단비'], ['noeul', '낙조 무희 노을'], ['suhyang', '해상사수 수향'], ['haram', '목동 하람'], ['halla', '백록담 설화신 한라']];
    function sbName(n, x) { return (n < 10 ? '0' : '') + n + '. ' + x[1]; }
    function sbKey(n, dmg) { return 'boss_' + (n < 10 ? '0' : '') + n + (dmg ? '_dmg' : '_normal'); }
    var out = {};
    out.matgo = {
      name: '한판 맞고',
      cats: [
        { id: 'back', name: '카드 뒷면', slots: [{ id: 'back', name: '화투 뒷면' }] },
        { id: 'card', name: '화투패 ' + MATGO_CARDS.length + '장', slots: MATGO_CARDS.map(function (id) { return { id: 'card:' + id, name: matgoName(id) }; }) },
        { id: 'bg', name: '배경 50장', slots: rng(1, 50).map(function (n) { return { id: 'bg:' + n, name: '배경 ' + n }; }) }
      ]
    };
    out.poker7 = {
      name: '한판 7포커',
      cats: [
        { id: 'deck', name: '카드 앞면 시트', slots: [{ id: 'deck', name: '14열 × 4행 카드 시트' }] },
        { id: 'back', name: '카드 뒷면', slots: [{ id: 'back', name: '카드 뒷면 그림' }] },
        { id: 'bg', name: '배경 ' + PK_BG.length + '장', slots: PK_BG.map(function (n, i) { return { id: 'bg:' + n, name: '배경 ' + (i + 1) }; }) }
      ]
    };
    out.slot777 = {
      name: '한판 777 슬롯',
      cats: [
        { id: 'sym', name: '릴 심볼 17', slots: [{ id: 'sym:S7', name: '777' }, { id: 'sym:DI', name: '다이아몬드' }, { id: 'sym:BE', name: '황금 종' }, { id: 'sym:CL', name: '클로버' }, { id: 'sym:CH', name: '체리' }, { id: 'sym:A', name: '카드 A' }, { id: 'sym:K', name: '카드 K' }, { id: 'sym:Q', name: '카드 Q' }, { id: 'sym:J', name: '카드 J' }, { id: 'sym:T', name: '카드 10' }, { id: 'sym:N', name: '카드 9' }, { id: 'sym:W', name: '와일드' }, { id: 'sym:S', name: '스캐터' }, { id: 'sym:B', name: '보너스' }, { id: 'sym:BAR1', name: 'BAR 1' }, { id: 'sym:BAR2', name: 'BAR 2' }, { id: 'sym:BAR3', name: 'BAR 3' }] },
        { id: 'bg', name: '배경·미소녀 70장', slots: SLOT777_BG.map(function (x) { return { id: 'bg:' + x[0], name: x[0] + '. ' + x[1] }; }) }
      ]
    };
    out.match3 = {
      name: 'Match3 낙하형',
      cats: [
        { id: 'gem', name: '보석 5종', slots: rng(1, 5).map(function (n) { return { id: 'gem:' + n, name: '보석 ' + n }; }) },
        { id: 'bg', name: '배경 20장', slots: rng(1, 20).map(function (n) { return { id: 'bg:' + n, name: '배경 ' + n }; }) }
      ]
    };
    out['match3-swap'] = {
      name: 'Match3 스왑형',
      cats: [
        { id: 'gem', name: '보석 5종', slots: rng(1, 5).map(function (n) { return { id: 'gem:' + n, name: '보석 ' + n }; }) },
        { id: 'bg', name: '배경 60장', slots: rng(1, 60).map(function (n) { return { id: 'bg:' + n, name: '배경 ' + n }; }) }
      ]
    };
    out.jigsaw = {
      name: '한판 직소',
      cats: [{ id: 'pic', name: '퍼즐 그림 10장', slots: JIG.map(function (x) { return { id: 'pic:' + x[0], name: x[0] + '. ' + x[1] }; }) }]
    };
    out.letter = {
      name: '한판 편지지',
      cats: (function () {
        var groups = [], seen = {};
        LETTER.forEach(function (x) { if (!seen[x[2]]) { seen[x[2]] = 1; groups.push(x[2]); } });
        return groups.map(function (g) {
          return { id: g, name: g, slots: LETTER.filter(function (x) { return x[2] === g; }).map(function (x) { return { id: 'design:' + x[0], name: x[1] }; }) };
        });
      })()
    };
    out.ladder = {
      name: '한판 사다리',
      cats: [{ id: 'board', name: '사다리 판', slots: [{ id: 'board', name: '사다리 판 배경' }] }]
    };
    out['block-duel'] = {
      name: '블록 듀얼',
      cats: [{ id: 'block', name: '블록 7종', slots: ['I', 'O', 'T', 'S', 'Z', 'J', 'L'].map(function (k) { return { id: 'block:' + k, name: k + ' 블록' }; }) }]
    };
    out.strike1945 = {
      name: '한판 1945',
      cats: [
        { id: 'boss', name: '보스 40종 · 정상', slots: SB.map(function (x, i) { return { id: 'boss:' + x[0], name: sbName(i + 1, x), key: sbKey(i + 1, false), src: 'boss2/' + x[0] + '.webp' }; }) },
        { id: 'dmg', name: '보스 40종 · 파괴 후', slots: SB.map(function (x, i) { return { id: 'dmg:' + x[0], name: sbName(i + 1, x) + ' (파괴)', key: sbKey(i + 1, true), src: 'boss2/' + x[0] + '_dmg.webp' }; }) }
      ]
    };
    /* 한판 상하이 — 스테이지 배경 12장 (bg:1~12). 기본은 절차적 Canvas 동양화, 여기 그림을 올리면 그 배경으로 바뀐다. */
    var SH_BG = ['거북이 · 클래식', '안개 대나무숲', '황혼 사막 오아시스', '봄 벚꽃 정원', '청룡 밤하늘', '달빛 연꽃 연못', '가을 단풍 고궁', '라벤더 노을', '홍등 야시장', '오로라 얼음 성채', '금박 봉황 전당', '보름달 은하수'];
    out.shanghai = {
      name: '한판 상하이',
      cats: [
        { id: 'bg', name: '스테이지 배경 12장', slots: SH_BG.map(function (nm, i) { return { id: 'bg:' + (i + 1), name: (i + 1) + '. ' + nm }; }) }
      ]
    };
    /* 한판 땅따먹기 — 스테이지 숨은 그림 10장 (art:1~10). 기본은 절차적 Canvas 일러스트, 관리자 그림을 올리면 그 그림으로 바뀐다. */
    var LAND_ART = ['별밤 등대', '벚꽃 달빛', '네온 도쿄', '에메랄드 산호초', '황금 사막 피라미드', '단풍 호수', '오로라 설산', '우주 성운', '크리스탈 동굴', '천공의 성'];
    out.land = {
      name: '한판 땅따먹기',
      cats: [
        { id: 'art', name: '스테이지 숨은 그림 10장', slots: LAND_ART.map(function (nm, i) { return { id: 'art:' + (i + 1), name: (i + 1) + '. ' + nm }; }) }
      ]
    };
    return out;
  })();
  function imgSlot(game, slotId) {
    var g = IMG_SLOTS[game];
    if (!g) return null;
    for (var i = 0; i < g.cats.length; i++) {
      var s = g.cats[i].slots;
      for (var j = 0; j < s.length; j++) if (s[j].id === slotId) return s[j];
    }
    return null;
  }


  /* ── 🎨 이미지 셋 (일반용 / 성인용) ────────────────────────────
     게임마다 미리 만들어 둔 그림 묶음. 관리자가 한 번에 골라 적용한다.
     셋 그림은 저장소 안 파일(portal_sets/)이라, 주고받는 메시지에는 주소만 담긴다.
       · 일반용 셋 — 게임에 원래 들어 있는 그림(기본값). 셋을 걷어 내면 그대로 보인다.
       · 성인용 셋 — 순화 전 그림. 관리자·성인입장 권한자에게만 보인다.
     개별 슬롯 그림(🖼️ 배경·🎴 게임 그림 탭)은 셋보다 먼저 적용된다. */
  var BASE = (function () {
    var src = '';
    try { if (DOC.currentScript && DOC.currentScript.src) src = DOC.currentScript.src; } catch (e) {}
    if (!src) {
      try {
        var ss = DOC.getElementsByTagName('script');
        for (var i = ss.length - 1; i >= 0; i--) {
          var s0 = ss[i].src || '';
          if (/portal_admin\.js/.test(s0)) { src = s0; break; }
        }
      } catch (e) {}
    }
    return src ? src.replace(/[?#].*$/, '').replace(/[^/]*$/, '') : '';
  })();
  function setUrl(p) { return p ? BASE + p : ''; }
  var SETS = {
    slot777: {
      name: '한판 777 슬롯',
      general: { label: '한복 · 고양이 · 코스모스', desc: '지금 게임에 든 그림' },
      adult: {
        label: '리조트 · 화보', desc: '순화 전 리조트·화보 40장', cover: 'bg:51',
        slots: {
          'bg:30': 'portal_sets/adult/slot777/30.webp',
          'bg:31': 'portal_sets/adult/slot777/31.webp',
          'bg:32': 'portal_sets/adult/slot777/32.webp',
          'bg:34': 'portal_sets/adult/slot777/34.webp',
          'bg:35': 'portal_sets/adult/slot777/35.webp',
          'bg:36': 'portal_sets/adult/slot777/36.webp',
          'bg:37': 'portal_sets/adult/slot777/37.webp',
          'bg:38': 'portal_sets/adult/slot777/38.webp',
          'bg:39': 'portal_sets/adult/slot777/39.webp',
          'bg:40': 'portal_sets/adult/slot777/40.webp',
          'bg:41': 'portal_sets/adult/slot777/41.webp',
          'bg:42': 'portal_sets/adult/slot777/42.webp',
          'bg:43': 'portal_sets/adult/slot777/43.webp',
          'bg:44': 'portal_sets/adult/slot777/44.webp',
          'bg:45': 'portal_sets/adult/slot777/45.webp',
          'bg:46': 'portal_sets/adult/slot777/46.webp',
          'bg:47': 'portal_sets/adult/slot777/47.webp',
          'bg:48': 'portal_sets/adult/slot777/48.webp',
          'bg:49': 'portal_sets/adult/slot777/49.webp',
          'bg:50': 'portal_sets/adult/slot777/50.webp',
          'bg:51': 'portal_sets/adult/slot777/51.webp',
          'bg:52': 'portal_sets/adult/slot777/52.webp',
          'bg:53': 'portal_sets/adult/slot777/53.webp',
          'bg:54': 'portal_sets/adult/slot777/54.webp',
          'bg:55': 'portal_sets/adult/slot777/55.webp',
          'bg:56': 'portal_sets/adult/slot777/56.webp',
          'bg:57': 'portal_sets/adult/slot777/57.webp',
          'bg:58': 'portal_sets/adult/slot777/58.webp',
          'bg:59': 'portal_sets/adult/slot777/59.webp',
          'bg:60': 'portal_sets/adult/slot777/60.webp',
          'bg:61': 'portal_sets/adult/slot777/61.webp',
          'bg:62': 'portal_sets/adult/slot777/62.webp',
          'bg:63': 'portal_sets/adult/slot777/63.webp',
          'bg:64': 'portal_sets/adult/slot777/64.webp',
          'bg:65': 'portal_sets/adult/slot777/65.webp',
          'bg:66': 'portal_sets/adult/slot777/66.webp',
          'bg:67': 'portal_sets/adult/slot777/67.webp',
          'bg:68': 'portal_sets/adult/slot777/68.webp',
          'bg:69': 'portal_sets/adult/slot777/69.webp',
          'bg:70': 'portal_sets/adult/slot777/70.webp'
        }
      }

    },
    poker7: {
      name: '한판 7포커',
      general: { label: '순화 배경', desc: '지금 게임에 든 그림' },
      adult: {
        label: '라운지 · 글래머', desc: '순화 전 라운지·글래머 48장', cover: 'bg:41',
        slots: {
          'bg:13': 'portal_sets/adult/poker7/13.webp',
          'bg:15': 'portal_sets/adult/poker7/15.webp',
          'bg:17': 'portal_sets/adult/poker7/17.webp',
          'bg:19': 'portal_sets/adult/poker7/19.webp',
          'bg:22': 'portal_sets/adult/poker7/22.webp',
          'bg:25': 'portal_sets/adult/poker7/25.webp',
          'bg:29': 'portal_sets/adult/poker7/29.webp',
          'bg:31': 'portal_sets/adult/poker7/31.webp',
          'bg:35': 'portal_sets/adult/poker7/35.webp',
          'bg:41': 'portal_sets/adult/poker7/41.webp',
          'bg:44': 'portal_sets/adult/poker7/44.webp',
          'bg:47': 'portal_sets/adult/poker7/47.webp',
          'bg:101': 'portal_sets/adult/poker7/101.webp',
          'bg:102': 'portal_sets/adult/poker7/102.webp',
          'bg:103': 'portal_sets/adult/poker7/103.webp',
          'bg:104': 'portal_sets/adult/poker7/104.webp',
          'bg:105': 'portal_sets/adult/poker7/105.webp',
          'bg:106': 'portal_sets/adult/poker7/106.webp',
          'bg:107': 'portal_sets/adult/poker7/107.webp',
          'bg:108': 'portal_sets/adult/poker7/108.webp',
          'bg:109': 'portal_sets/adult/poker7/109.webp',
          'bg:110': 'portal_sets/adult/poker7/110.webp',
          'bg:111': 'portal_sets/adult/poker7/111.webp',
          'bg:112': 'portal_sets/adult/poker7/112.webp',
          'bg:113': 'portal_sets/adult/poker7/113.webp',
          'bg:114': 'portal_sets/adult/poker7/114.webp',
          'bg:115': 'portal_sets/adult/poker7/115.webp',
          'bg:116': 'portal_sets/adult/poker7/116.webp',
          'bg:117': 'portal_sets/adult/poker7/117.webp',
          'bg:118': 'portal_sets/adult/poker7/118.webp',
          'bg:119': 'portal_sets/adult/poker7/119.webp',
          'bg:120': 'portal_sets/adult/poker7/120.webp',
          'bg:121': 'portal_sets/adult/poker7/121.webp',
          'bg:122': 'portal_sets/adult/poker7/122.webp',
          'bg:123': 'portal_sets/adult/poker7/123.webp',
          'bg:124': 'portal_sets/adult/poker7/124.webp',
          'bg:125': 'portal_sets/adult/poker7/125.webp',
          'bg:127': 'portal_sets/adult/poker7/127.webp',
          'bg:128': 'portal_sets/adult/poker7/128.webp',
          'bg:129': 'portal_sets/adult/poker7/129.webp',
          'bg:130': 'portal_sets/adult/poker7/130.webp',
          'bg:131': 'portal_sets/adult/poker7/131.webp',
          'bg:132': 'portal_sets/adult/poker7/132.webp',
          'bg:133': 'portal_sets/adult/poker7/133.webp',
          'bg:134': 'portal_sets/adult/poker7/134.webp',
          'bg:136': 'portal_sets/adult/poker7/136.webp',
          'bg:137': 'portal_sets/adult/poker7/137.webp',
          'bg:138': 'portal_sets/adult/poker7/138.webp'
        }
      }

    },
    match3: {
      name: 'Match3 낙하형',
      general: { label: '풍경 20장', desc: '지금 게임에 든 그림' },
      adult: {
        label: '글래머 20장', desc: '순화 전 소녀 배경 20장', cover: 'bg:1',
        slots: {
          'bg:1': 'portal_sets/adult/match3/1.webp',
          'bg:2': 'portal_sets/adult/match3/2.webp',
          'bg:3': 'portal_sets/adult/match3/3.webp',
          'bg:4': 'portal_sets/adult/match3/4.webp',
          'bg:5': 'portal_sets/adult/match3/5.webp',
          'bg:6': 'portal_sets/adult/match3/6.webp',
          'bg:7': 'portal_sets/adult/match3/7.webp',
          'bg:8': 'portal_sets/adult/match3/8.webp',
          'bg:9': 'portal_sets/adult/match3/9.webp',
          'bg:10': 'portal_sets/adult/match3/10.webp',
          'bg:11': 'portal_sets/adult/match3/11.webp',
          'bg:12': 'portal_sets/adult/match3/12.webp',
          'bg:13': 'portal_sets/adult/match3/13.webp',
          'bg:14': 'portal_sets/adult/match3/14.webp',
          'bg:15': 'portal_sets/adult/match3/15.webp',
          'bg:16': 'portal_sets/adult/match3/16.webp',
          'bg:17': 'portal_sets/adult/match3/17.webp',
          'bg:18': 'portal_sets/adult/match3/18.webp',
          'bg:19': 'portal_sets/adult/match3/19.webp',
          'bg:20': 'portal_sets/adult/match3/20.webp'
        }
      }

    },
    'match3-swap': {
      name: 'Match3 스왑형',
      general: { label: '건전 일러스트', desc: '지금 게임에 든 그림' },
      adult: {
        label: '글래머 30장', desc: '순화 전 소녀 배경 30장', cover: 'bg:2',
        slots: {
          'bg:1': 'portal_sets/adult/match3-swap/1.webp',
          'bg:2': 'portal_sets/adult/match3-swap/2.webp',
          'bg:3': 'portal_sets/adult/match3-swap/3.webp',
          'bg:6': 'portal_sets/adult/match3-swap/6.webp',
          'bg:9': 'portal_sets/adult/match3-swap/9.webp',
          'bg:10': 'portal_sets/adult/match3-swap/10.webp',
          'bg:12': 'portal_sets/adult/match3-swap/12.webp',
          'bg:13': 'portal_sets/adult/match3-swap/13.webp',
          'bg:14': 'portal_sets/adult/match3-swap/14.webp',
          'bg:15': 'portal_sets/adult/match3-swap/15.webp',
          'bg:16': 'portal_sets/adult/match3-swap/16.webp',
          'bg:17': 'portal_sets/adult/match3-swap/17.webp',
          'bg:18': 'portal_sets/adult/match3-swap/18.webp',
          'bg:19': 'portal_sets/adult/match3-swap/19.webp',
          'bg:20': 'portal_sets/adult/match3-swap/20.webp',
          'bg:21': 'portal_sets/adult/match3-swap/21.webp',
          'bg:22': 'portal_sets/adult/match3-swap/22.webp',
          'bg:23': 'portal_sets/adult/match3-swap/23.webp',
          'bg:26': 'portal_sets/adult/match3-swap/26.webp',
          'bg:29': 'portal_sets/adult/match3-swap/29.webp',
          'bg:30': 'portal_sets/adult/match3-swap/30.webp',
          'bg:32': 'portal_sets/adult/match3-swap/32.webp',
          'bg:33': 'portal_sets/adult/match3-swap/33.webp',
          'bg:34': 'portal_sets/adult/match3-swap/34.webp',
          'bg:35': 'portal_sets/adult/match3-swap/35.webp',
          'bg:36': 'portal_sets/adult/match3-swap/36.webp',
          'bg:37': 'portal_sets/adult/match3-swap/37.webp',
          'bg:38': 'portal_sets/adult/match3-swap/38.webp',
          'bg:39': 'portal_sets/adult/match3-swap/39.webp',
          'bg:40': 'portal_sets/adult/match3-swap/40.webp'
        }
      }
    },
    /* 한판 상하이 — 일반용은 절차적 Canvas 동양화 12종(기본 그림), 성인용 셋은 화보 배경 12장.
       성인용 셋은 관리자·성인입장 권한자에게만 적용·표시된다(portal_admin 의 seeAdult 게이트). */
    shanghai: {
      name: '한판 상하이',
      general: { label: '동양화 배경 12종', desc: '지금 게임에 든 절차적 동양화 배경' },
      adult: {
        label: '화보 배경 12장', desc: '성인용 화보 배경 12장(관리자·성인입장 권한자에게만)', cover: 'bg:1',
        slots: {
          'bg:1': 'portal_sets/adult/shanghai/1.webp',
          'bg:2': 'portal_sets/adult/shanghai/2.webp',
          'bg:3': 'portal_sets/adult/shanghai/3.webp',
          'bg:4': 'portal_sets/adult/shanghai/4.webp',
          'bg:5': 'portal_sets/adult/shanghai/5.webp',
          'bg:6': 'portal_sets/adult/shanghai/6.webp',
          'bg:7': 'portal_sets/adult/shanghai/7.webp',
          'bg:8': 'portal_sets/adult/shanghai/8.webp',
          'bg:9': 'portal_sets/adult/shanghai/9.webp',
          'bg:10': 'portal_sets/adult/shanghai/10.webp',
          'bg:11': 'portal_sets/adult/shanghai/11.webp',
          'bg:12': 'portal_sets/adult/shanghai/12.webp'
        }
      }
    },
    /* 한판 땅따먹기 — 일반용은 절차적 Canvas 일러스트 10장(기본 그림), 성인용 셋은 관리자 전용 화보 10장
       (기존 포털 성인용 자산 재사용 · 새 생성 0원). 성인용 셋은 관리자·성인입장 권한자에게만 적용·표시된다. */
    land: {
      name: '한판 땅따먹기',
      general: { label: '건전 일러스트 10장', desc: '지금 게임에 든 절차적 일러스트' },
      adult: {
        label: '글래머 화보 10장', desc: '관리자 전용 화보 10장 (로그아웃하면 기본 그림으로 돌아간다)', cover: 'art:1',
        slots: {
          'art:1': 'portal_sets/adult/slot777/30.webp',
          'art:2': 'portal_sets/adult/slot777/32.webp',
          'art:3': 'portal_sets/adult/slot777/35.webp',
          'art:4': 'portal_sets/adult/slot777/36.webp',
          'art:5': 'portal_sets/adult/slot777/39.webp',
          'art:6': 'portal_sets/adult/slot777/40.webp',
          'art:7': 'portal_sets/adult/slot777/41.webp',
          'art:8': 'portal_sets/adult/slot777/44.webp',
          'art:9': 'portal_sets/adult/slot777/47.webp',
          'art:10': 'portal_sets/adult/slot777/66.webp'
        }
      }
    }
  };
  function setDef(gameId, id) {
    var g = SETS[gameId];
    return (g && id && g[id]) ? g[id] : null;
  }

  /* ── 상태 ───────────────────────────────────────────────── */
  var shared = { games: {} };        /* 게임 id -> { at, activeId, list:[...] } */
  var cfg = { at: 0, adultGames: {}, sets: {}, undo: {} };   /* undo: 게임 id -> 무르기 횟수(0~ / -1 무제한) */
  var setDev = { map: {} };          /* 이 기기 — 게임 id -> { general, adult, at } */
  var SET_DEV_KEY = 'gamezone.admin.sets.v1';
  var perm = { at: 0, map: {} };     /* 정규화 닉네임 -> { nick, adult, img, block, at } */
  var dev = {};                      /* 게임 id -> { activeId, list:[...] } */
  var deviceReady = false;
  var subsDone = false;

  function nowId() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pick(list, id) {
    if (!list || !id) return null;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return null;
  }

  /* ── SHA-256 (crypto.subtle 이 없는 환경용 순수 JS) ───────── */
  function sha256js(msg) {
    function rr(v, n) { return (v >>> n) | (v << (32 - n)); }
    var K = [], H = [1779033703, 3144134277, 1013904242, 2773480762, 1359893119, 2600822924, 528734635, 1541459225];
    (function () {
      var n = 2;
      while (K.length < 64) {
        var prime = true;
        for (var f = 2; f * f <= n; f++) if (n % f === 0) { prime = false; break; }
        if (prime) {
          if (K.length < 64) K.push((Math.pow(n, 1 / 3) * 4294967296) | 0);
        }
        n++;
      }
    })();
    var bytes = [];
    for (var i = 0; i < msg.length; i++) {
      var c = msg.charCodeAt(i);
      if (c < 128) bytes.push(c);
      else if (c < 2048) { bytes.push(192 | (c >> 6), 128 | (c & 63)); }
      else { bytes.push(224 | (c >> 12), 128 | ((c >> 6) & 63), 128 | (c & 63)); }
    }
    var bitLen = bytes.length * 8;
    bytes.push(128);
    while (bytes.length % 64 !== 56) bytes.push(0);
    for (var i2 = 7; i2 >= 0; i2--) bytes.push((bitLen / Math.pow(2, i2 * 8)) & 255);
    var w = new Array(64);
    for (var off = 0; off < bytes.length; off += 64) {
      for (var j = 0; j < 16; j++) {
        w[j] = (bytes[off + j * 4] << 24) | (bytes[off + j * 4 + 1] << 16) | (bytes[off + j * 4 + 2] << 8) | bytes[off + j * 4 + 3];
      }
      for (var j2 = 16; j2 < 64; j2++) {
        var s0 = rr(w[j2 - 15], 7) ^ rr(w[j2 - 15], 18) ^ (w[j2 - 15] >>> 3);
        var s1 = rr(w[j2 - 2], 17) ^ rr(w[j2 - 2], 19) ^ (w[j2 - 2] >>> 10);
        w[j2] = (w[j2 - 16] + s0 + w[j2 - 7] + s1) | 0;
      }
      var a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (var k = 0; k < 64; k++) {
        var S1 = rr(e, 6) ^ rr(e, 11) ^ rr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var t1 = (h + S1 + ch + K[k] + w[k]) | 0;
        var S0 = rr(a, 2) ^ rr(a, 13) ^ rr(a, 22);
        var mj = (a & b) ^ (a & c) ^ (b & c);
        var t2 = (S0 + mj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      H[0] = (H[0] + a) | 0; H[1] = (H[1] + b) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0;
      H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
    }
    return H.map(function (x) { return ('00000000' + (x >>> 0).toString(16)).slice(-8); }).join('');
  }
  function sha256(text) {
    if (root.crypto && root.crypto.subtle && root.TextEncoder) {
      try {
        return root.crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)).then(function (buf) {
          var b = new Uint8Array(buf), s = '';
          for (var i = 0; i < b.length; i++) s += ('0' + b[i].toString(16)).slice(-2);
          return s;
        }, function () { return sha256js(text); });
      } catch (e) { /* 아래 순수 JS */ }
    }
    return Promise.resolve(sha256js(text));
  }

  /* ── 관리자 세션 (닉네임 + 암호) ───────────────────────────── */
  function currentNick() {
    try {
      if (root.PortalPresence && root.PortalPresence.me) {
        var m = root.PortalPresence.me();
        if (m && m.nick) return String(m.nick).trim();
      }
    } catch (e) {}
    try {
      var p = JSON.parse(root.localStorage.getItem('gamezone.profile.v1') || 'null');
      if (p && p.nick) return String(p.nick).trim();
    } catch (e) {}
    return '';
  }
  function nickOk() { return currentNick() === ADMIN_NICK; }
  function rawSession() {
    try {
      var s = JSON.parse(root.localStorage.getItem(SESS_KEY) || 'null');
      if (s && s.ok && s.hash === ADMIN_HASH) return s;
    } catch (e) {}
    return null;
  }
  /* 관리자 권한은 지금 닉네임이 '석호'일 때만 — 아니면 저장된 세션도 즉시 무효로 한다 */
  function isAdmin() {
    var s = rawSession();
    if (!s) return false;
    if (!nickOk()) {
      try { root.localStorage.removeItem(SESS_KEY); } catch (e) {}
      return false;
    }
    return true;
  }
  /* ── 닉네임별 권한 ──────────────────────────────────────────
     석호(관리자)는 언제나 모든 권한을 가진다. 일반 닉네임은 관리자가 준 권한만 쓴다.
       adult — 성인용 게임 카드·성인용 배경/그림을 볼 수 있다
       img   — 관리자 패널에서 자기 기기의 배경·그림을 바꿀 수 있다
       block — 접속을 막는다 */
  function normNickKey(n) { return String(n == null ? '' : n).replace(/\s+/g, ' ').trim().toLowerCase(); }
  function permOf(nick) {
    var k = normNickKey(nick);
    if (!k) return null;
    return perm.map[k] || null;
  }
  function seeAdult() { return isAdmin() || !!(permOf(currentNick()) || {}).adult; }
  function canEditImages() { return isAdmin() || !!(permOf(currentNick()) || {}).img; }
  function isBlocked() { return !isAdmin() && !!(permOf(currentNick()) || {}).block; }
  function onPermRec(text) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'perm') return;
    if ((perm.at || 0) > (r.at || 0)) return;
    perm = { at: r.at || 0, map: r.map || {} };
    try { root.localStorage.setItem('gamezone.admin.perm.v1', JSON.stringify(perm)); } catch (e) {}
    paintAll();
    applyToGamePage();
  }
  function publishPerm() {
    var b = bus();
    perm.at = Date.now();
    try { root.localStorage.setItem('gamezone.admin.perm.v1', JSON.stringify(perm)); } catch (e) {}
    if (!b) return 0;
    return b.publish(PERM_TOPIC, { t: 'perm', at: perm.at, map: perm.map }, true);
  }
  function setPerm(nick, field, on) {
    var k = normNickKey(nick);
    if (!k) return null;
    var e = perm.map[k] || { nick: String(nick).trim(), at: 0 };
    e.nick = String(nick).trim();
    if (field === 'adult' || field === 'img' || field === 'block') {
      if (on) e[field] = 1; else delete e[field];
    }
    e.at = Date.now();
    perm.map[k] = e;
    publishPerm();
    paintAll();
    applyToGamePage();
    return e;
  }
  function delPerm(nick) {
    var k = normNickKey(nick);
    if (!k) return;
    delete perm.map[k];
    publishPerm();
    paintAll();
    applyToGamePage();
  }
  function permList() {
    var out = [], seen = {};
    function add(nick, ts) {
      var k = normNickKey(nick);
      if (!k || seen[k]) return;
      seen[k] = 1;
      var e = perm.map[k] || {};
      out.push({ nick: String(nick).trim(), key: k, adult: !!e.adult, img: !!e.img, block: !!e.block, ts: ts || e.at || 0 });
    }
    try {
      var reg = (root.PortalPresence && root.PortalPresence.nickRegistry && root.PortalPresence.nickRegistry()) || {};
      Object.keys(reg).forEach(function (uid) { if (reg[uid] && reg[uid].nick) add(reg[uid].nick, reg[uid].ts); });
      var peers = (root.PortalPresence && root.PortalPresence.peers && root.PortalPresence.peers()) || [];
      peers.forEach(function (p) { add(p.nick, p.ts); });
    } catch (e) {}
    for (var k2 in perm.map) if (perm.map[k2] && perm.map[k2].nick) add(perm.map[k2].nick, perm.map[k2].at);
    out.sort(function (a, b) { return String(a.nick).localeCompare(String(b.nick)); });
    return out;
  }
  function loginDetail(pw) {
    if (!nickOk()) {
      return Promise.resolve({ ok: false, error: 'nick', nick: currentNick() });
    }
    return sha256(String(pw == null ? '' : pw)).then(function (h) {
      if (h !== ADMIN_HASH) return { ok: false, error: 'pw' };
      try { root.localStorage.setItem(SESS_KEY, JSON.stringify({ ok: true, hash: h, nick: ADMIN_NICK, at: Date.now() })); } catch (e) {}
      paintAll();
      return { ok: true };
    });
  }
  function login(pw) { return loginDetail(pw).then(function (r) { return !!r.ok; }); }
  /* 닉네임 가입·변경 창에서 ‘석호’를 넣었을 때 쓰는 확인 — 닉네임 조건 없이 암호만 본다.
     맞으면 그때 가입을 마치고 grantSession() 으로 관리자 권한까지 함께 켠다. */
  function adminCheck(pw) {
    return sha256(String(pw == null ? '' : pw)).then(function (h) { return h === ADMIN_HASH; });
  }
  function grantSession() {
    if (!nickOk()) return false;
    try { root.localStorage.setItem(SESS_KEY, JSON.stringify({ ok: true, hash: ADMIN_HASH, nick: ADMIN_NICK, at: Date.now() })); }
    catch (e) { return false; }
    paintAll();
    return true;
  }
  function isProtectedNick(n) { return String(n == null ? '' : n).trim() === ADMIN_NICK; }
  function logout() {
    try { root.localStorage.removeItem(SESS_KEY); } catch (e) {}
    var w = DOC.getElementById('paPanel'); if (w && w.parentNode) w.parentNode.removeChild(w);
    paintAll();
  }

  /* ── IndexedDB (이 기기 저장) ───────────────────────────── */
  var dbp = null;
  function openDB() {
    if (dbp) return dbp;
    dbp = new Promise(function (res, rej) {
      if (!root.indexedDB) return rej(new Error('no-idb'));
      var r;
      try { r = root.indexedDB.open(DEV_DB, DEV_VER); } catch (e) { return rej(e); }
      r.onupgradeneeded = function () {
        var db = r.result;
        if (!db.objectStoreNames.contains(ST_DEV)) db.createObjectStore(ST_DEV, { keyPath: 'game' });
        if (!db.objectStoreNames.contains(ST_SHARED)) db.createObjectStore(ST_SHARED, { keyPath: 'game' });
        /* v2 — 배경 말고 다른 그림(화투패·카드 뒷면·심볼·퍼즐 그림 등) 슬롯 */
        if (!db.objectStoreNames.contains(ST_IMG)) db.createObjectStore(ST_IMG, { keyPath: 'key' });
        if (!db.objectStoreNames.contains(ST_IMGC)) db.createObjectStore(ST_IMGC, { keyPath: 'key' });
      };
      r.onsuccess = function () { res(r.result); };
      r.onerror = function () { rej(r.error || new Error('idb')); };
    });
    return dbp;
  }
  function idbGet(store, key) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readonly'), q = t.objectStore(store).get(key);
        q.onsuccess = function () { res(q.result || null); };
        q.onerror = function () { rej(q.error); };
      });
    });
  }
  function idbPut(store, val) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readwrite');
        t.objectStore(store).put(val);
        t.oncomplete = function () { res(val); };
        t.onerror = function () { rej(t.error); };
      });
    });
  }
  function idbAll(store) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readonly'), q = t.objectStore(store).getAll();
        q.onsuccess = function () { res(q.result || []); };
        q.onerror = function () { rej(q.error); };
      });
    });
  }
  function loadDevice() {
    return idbAll(ST_DEV).then(function (arr) {
      (arr || []).forEach(function (r) {
        if (!r || !r.game) return;
        if (PAGE_GAME && r.game !== PAGE_GAME) return;    /* 게임 페이지는 그 게임 것만 */
        dev[r.game] = r;
      });
      deviceReady = true;
      return arr;
    }).catch(function () { deviceReady = true; return []; });
  }
  function saveDevice(gameId) {
    var rec = dev[gameId] || { game: gameId, activeId: '', list: [] };
    dev[gameId] = rec;
    return idbPut(ST_DEV, rec).catch(function () {});
  }

  /* ── 공용 저장 (MQTT 보존 메시지 + 이 기기 캐시) ─────────── */
  function bus() { return root.PortalPresence && root.PortalPresence.bus; }
  function onBgRec(text, topic) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'bg' || !r.game || !GAME[r.game]) return;
    var cur = shared.games[r.game];
    if (cur && (cur.at || 0) > (r.at || 0)) return;
    var rec = { at: r.at || 0, activeId: r.activeId || '', list: r.list || [] };
    shared.games[r.game] = rec;
    idbPut(ST_SHARED, { game: r.game, at: rec.at, activeId: rec.activeId, list: rec.list }).catch(function () {});
    paintAll(r.game);
  }
  function onCfgRec(text) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'cfg') return;
    if ((cfg.at || 0) > (r.at || 0)) return;
    cfg = { at: r.at || 0, adultGames: r.adultGames || {}, sets: r.sets || {}, undo: r.undo || cfg.undo || {} };
    /* 셋이 바뀌면 게임 안 그림도 다시 계산한다 */
    applyAllImgHooks();
    if (PAGE_GAME) applyToGamePage();
    try { root.localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify(cfg)); } catch (e) {}
    paintAll();
  }
  function subscribe() {
    var b = bus();
    if (!b || subsDone) return;
    subsDone = true;
    b.watch(BG_TOPIC + '#', onBgRec);
    b.watch(IMG_TOPIC + '#', onImgRec);
    b.watch(PERM_TOPIC, onPermRec);
    b.watch(CFG_TOPIC, onCfgRec);
    /* 다시 연결된 뒤에는 슬롯 그림도 한 번 더 확인한다(보존 메시지는 구독 즉시 온다) */
    for (var k in imgHooks) applyGameImg(k);
    try { if (window.CustomEvent) root.dispatchEvent(new CustomEvent('gz-bus', { detail: { ready: b.ready() } })); } catch (e) {}
  }
  function publishBg(gameId) {
    var b = bus();
    var rec = shared.games[gameId];
    if (!b || !rec) return 0;
    rec.at = Date.now();
    return b.publish(BG_TOPIC + gameId, { t: 'bg', game: gameId, at: rec.at, activeId: rec.activeId, list: rec.list }, true);
  }
  function publishCfg() {
    var b = bus();
    cfg.at = Date.now();
    /* 이 기기(관리자)에도 바로 저장 — 게임 페이지는 이 값을 localStorage 에서도 읽는다 */
    saveCfg();
    if (!b) return 0;
    return b.publish(CFG_TOPIC, { t: 'cfg', at: cfg.at, adultGames: cfg.adultGames, sets: cfg.sets || {}, undo: cfg.undo || {} }, true);
  }
  function saveCfg() {
    try { root.localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify({ at: cfg.at || 0, adultGames: cfg.adultGames || {}, sets: cfg.sets || {}, undo: cfg.undo || {} })); } catch (e) {}
  }

  /* ── 무르기 횟수 (게임 설정) ─────────────────────────────────
     게임 id -> 0,1,2,3,5,10 / -1(무제한). 없으면 기본 3회.
     장기·오목은 시작할 때 이 값을 읽는다(portal_gamecfg.js). */
  var UNDO_DEFAULT = 3;
  var UNDO_CHOICES = [0, 1, 2, 3, 5, -1];
  function undoOf(gameId) {
    var v = (cfg.undo && gameId in cfg.undo) ? cfg.undo[gameId] : null;
    if (v == null) return UNDO_DEFAULT;
    var n = parseInt(v, 10);
    if (!isFinite(n)) return UNDO_DEFAULT;
    return n < 0 ? -1 : Math.min(99, n);
  }
  function undoLabel(v) { return v < 0 ? '무제한' : (v + '회'); }
  function setUndo(gameId, v) {
    if (!cfg.undo) cfg.undo = {};
    cfg.undo[gameId] = v;
    publishCfg();
  }

  /* ── 배경 고르기 ────────────────────────────────────────── */
  function isAdultGame(gameId) { return !!(cfg.adultGames && cfg.adultGames[gameId]); }

  /* ── 셋 상태 — 이 기기(관리자) > 공용 순으로 겹쳐서 본다 ──────
     general/adult 칸에 셋 id('general'|'adult')가 들어 있고, at 은 마지막으로 셋을
     적용한 시각이다. 그보다 먼저 올린 개별 그림은 셋에 밀린 것으로 본다. */
  function setLayer(gameId) {
    var sh = (cfg.sets && cfg.sets[gameId]) || null;
    var dv = (isAdmin() && setDev.map[gameId]) || null;
    if (!sh && !dv) return null;
    if (dv && dv.own) {
      return { general: dv.general || '', adult: dv.adult || '', atDev: dv.at || 0, atShared: (sh && sh.at) || 0, src: 'device' };
    }
    return {
      general: (dv && dv.general) || (sh && sh.general) || '',
      adult: (dv && dv.adult) || (sh && sh.adult) || '',
      atDev: (dv && dv.at) || 0,
      atShared: (sh && sh.at) || 0,
      src: (dv && (dv.general || dv.adult)) ? 'device' : 'shared'
    };
  }
  /* 이 화면(권한)에서 볼 셋 id — 관리자·성인입장이면 성인용, 아니면 일반용 */
  function setForViewer(gameId) {
    var L = setLayer(gameId);
    if (!L) return '';
    if (seeAdult() && L.adult) return L.adult;
    return L.general || '';
  }
  /* 슬롯 하나에 셋이 정해 둔 그림 주소 (없으면 '') */
  function setSlotUrl(gameId, slot) {
    var L = setLayer(gameId);
    if (!L) return '';
    var see = seeAdult(), d = null;
    if (see && L.adult) d = setDef(gameId, L.adult);
    var p = d && d.slots && d.slots[slot];
    if (!p && L.general) { d = setDef(gameId, L.general); p = d && d.slots && d.slots[slot]; }
    return p ? setUrl(p) : '';
  }
  /* 포털 카드·게임 배경에 쓸 셋 대표 그림 */
  function setCover(gameId) {
    var id = setForViewer(gameId);
    var d = setDef(gameId, id);
    if (!d || !d.cover) return null;
    var p = d.slots && d.slots[d.cover];
    if (!p) return null;
    return { url: setUrl(p), grade: id === 'adult' ? 'adult' : 'general', src: 'set', setId: id };
  }
  function findBg(gameId) {
    var adm = isAdmin(), see = seeAdult();
    var L = setLayer(gameId);
    var d = dev[gameId];
    if (adm && d && d.activeId) {
      var a = pick(d.list, d.activeId);
      if (a && (!L || (a.ts || 0) > L.atDev)) return { url: a.data, grade: a.grade || 'general', src: 'device', item: a };
    }
    var s = shared.games[gameId];
    if (s && s.activeId) {
      var a2 = pick(s.list, s.activeId);
      if (a2 && (see || (a2.grade || 'general') !== 'adult') && (!L || (a2.ts || 0) > L.atShared)) {
        return { url: a2.data, grade: a2.grade || 'general', src: 'shared', item: a2 };
      }
    }
    return setCover(gameId);
  }
  function bgUrlFor(gameId) { var b = findBg(gameId); return b ? b.url : ''; }
  function listFor(gameId, src) {
    var rec = src === 'device' ? dev[gameId] : shared.games[gameId];
    var arr = (rec && rec.list) ? rec.list.slice() : [];
    if (src === 'shared' && !seeAdult()) arr = arr.filter(function (x) { return (x.grade || 'general') !== 'adult'; });
    return arr;
  }

  /* ── 이미지 슬롯 — 배경 말고 다른 그림(화투패·심볼·퍼즐 그림 등) ──
     저장 구조는 배경과 같다: 이 기기(IndexedDB 'img') + 공용(보존 메시지, 슬롯마다 한 주제).
     게임 페이지는 window.PA_APPLY_IMG(map) 으로 받은 {슬롯id: 주소} 를 실제 그림에 적용한다. */
  var imgShared = {};               /* '게임/슬롯' -> { at, activeId, list } */
  var imgDev = {};                  /* '게임/슬롯' -> { key, activeId, list } */
  var imgHooks = {};                /* 게임 id -> [fn] */
  var IMG_MAX_LIST = 3;             /* 슬롯마다 보관하는 그림 수 */

  function imgKeyOf(g, s) { return g + '/' + s; }
  function imgTopic(g, s) { return IMG_TOPIC + g + '/' + String(s).replace(/[^A-Za-z0-9_-]/g, '_'); }
  function imgItems(game, slot) {
    var key = imgKeyOf(game, slot), out = [];
    var d = imgDev[key];
    if (d && d.list) d.list.forEach(function (x) { out.push({ item: x, src: 'device' }); });
    var sh = imgShared[key];
    if (sh && sh.list) sh.list.forEach(function (x) { out.push({ item: x, src: 'shared' }); });
    return out;
  }
  function imgFind(game, slot, src) {
    var key = imgKeyOf(game, slot);
    var rec = src === 'device' ? imgDev[key] : imgShared[key];
    if (!rec || !rec.activeId) return null;
    return pick(rec.list, rec.activeId);
  }
  /* 지금 이 화면에 적용할 그림 — 관리자는 이 기기 그림이 먼저, 일반 사용자는 공용(일반용)만 */
  function imgUrlFor(game, slot) {
    var see = seeAdult();
    var L = setLayer(game);
    var a = imgFind(game, slot, 'device');
    /* 이 기기 그림도 공개 등급이 '성인용'이면 관리자·성인입장 권한자에게만 —
       관리자 로그아웃 뒤 같은 기기에서 일반 사용자로 열어도 보이지 않는다 */
    if (a && (see || (a.grade || 'general') !== 'adult') && (!L || (a.ts || 0) > L.atDev)) return a.data;
    var b = imgFind(game, slot, 'shared');
    if (b && (see || (b.grade || 'general') !== 'adult') && (!L || (b.ts || 0) > L.atShared)) return b.data;
    return setSlotUrl(game, slot);
  }
  function imgMapFor(game) {
    var g = IMG_SLOTS[game], out = {};
    if (!g) return out;
    g.cats.forEach(function (c) {
      c.slots.forEach(function (sl) {
        var u = imgUrlFor(game, sl.id);
        if (u) out[sl.id] = u;
      });
    });
    return out;
  }
  function applyGameImg(game) {
    if (!game) return;
    var map = imgMapFor(game);
    (imgHooks[game] || []).forEach(function (fn) { try { fn(map); } catch (e) {} });
    if (PAGE_GAME === game && typeof root.PA_APPLY_IMG === 'function') {
      try { root.PA_APPLY_IMG(map); } catch (e) {}
    }
  }
  function applyAllImgHooks() {
    for (var g in imgHooks) applyGameImg(g);
    if (PAGE_GAME) applyGameImg(PAGE_GAME);
  }
  function onImg(game, fn) {
    if (!game || typeof fn !== 'function') return;
    (imgHooks[game] = imgHooks[game] || []).push(fn);
    try { fn(imgMapFor(game)); } catch (e) {}
  }
  function onImgRec(text, topic) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'img' || !r.game || !r.slot) return;
    var key = imgKeyOf(r.game, r.slot);
    var cur = imgShared[key];
    if (cur && (cur.at || 0) > (r.at || 0)) return;
    var rec = { at: r.at || 0, activeId: r.activeId || '', list: r.list || [] };
    imgShared[key] = rec;
    idbPut(ST_IMGC, { key: key, at: rec.at, activeId: rec.activeId, list: rec.list }).catch(function () {});
    applyGameImg(r.game);
  }
  /* 공용 중계는 한꺼번에 여러 장을 밀면 일부가 유실된다(시험에서 확인).
     슬롯마다 0.45초 간격으로 차례로 올리고, 보존 메시지는 한 번 더 올려 도착률을 높힌다. */
  var imgQ = [], imgQT = null;
  function publishImg(game, slot) {
    var b = bus(), key = imgKeyOf(game, slot), rec = imgShared[key];
    if (!rec) return 0;
    rec.at = Date.now();
    if (imgQ.indexOf(key) < 0) imgQ.push(key);
    pumpImgQ();
    return b ? 1 : 0;
  }
  function pumpImgQ() {
    if (imgQT) return;
    imgQT = setTimeout(function () {
      imgQT = null;
      var key = imgQ.shift();
      if (!key) return;
      var i = key.indexOf('/'), game = key.slice(0, i), slot = key.slice(i + 1), rec = imgShared[key], b = bus();
      if (b && rec) {
        /* 같은 내용을 몇 번 더 올린다 — 공개 브로커가 보존 메시지를 가끔 흘린다 */
        [0, 600, 1800, 4000].forEach(function (d) {
          setTimeout(function () {
            var bb = bus(), r2 = imgShared[key];
            if (!bb || !r2) return;
            bb.publish(imgTopic(game, slot), { t: 'img', game: game, slot: slot, at: r2.at, activeId: r2.activeId, list: r2.list }, true);
          }, d);
        });
      }
      pumpImgQ();
    }, 450);
  }
  function loadImgCache() {
    return idbAll(ST_IMGC).then(function (arr) {
      (arr || []).forEach(function (r) {
        if (!r || !r.key) return;
        if (PAGE_GAME && r.key.indexOf(PAGE_GAME + '/') !== 0) return;   /* 게임 페이지는 그 게임 것만 */
        imgShared[r.key] = { at: r.at || 0, activeId: r.activeId || '', list: r.list || [] };
      });
      applyAllImgHooks();
    }).catch(function () {});
  }
  function loadImgDevice() {
    return idbAll(ST_IMG).then(function (arr) {
      (arr || []).forEach(function (r) {
        if (!r || !r.key) return;
        if (PAGE_GAME && r.key.indexOf(PAGE_GAME + '/') !== 0) return;   /* 게임 페이지는 그 게임 것만 */
        imgDev[r.key] = r;
      });
      applyAllImgHooks();
    }).catch(function () {});
  }
  function saveImgDevice(key) {
    var rec = imgDev[key] || { key: key, activeId: '', list: [] };
    imgDev[key] = rec;
    return idbPut(ST_IMG, rec).catch(function () {});
  }
  /* 공용(보존 메시지)으로 올릴 수 있는 크기로 줄인다 — 공개 브로커는 큰 메시지를 버린다.
     실측: 약 6만 자는 도착, 16만 자는 유실. 9만 자 아래로 맞춘다. */
  var IMG_SHARED_MAX_CHARS = 90000;
  function fitShared(dataUrl) {
    if (!dataUrl || dataUrl.length <= IMG_SHARED_MAX_CHARS) return Promise.resolve(dataUrl);
    return new Promise(function (res) {
      var im = new Image();
      im.onload = function () {
        var sides = [900, 760, 640, 540, 460, 380];
        var quals = [0.7, 0.62, 0.55, 0.48, 0.42];
        for (var a = 0; a < sides.length; a++) {
          for (var b = 0; b < quals.length; b++) {
            try {
              var w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
              var k = Math.min(1, sides[a] / Math.max(w, h));
              var cv = DOC.createElement('canvas');
              cv.width = Math.max(1, Math.round(w * k));
              cv.height = Math.max(1, Math.round(h * k));
              var cx = cv.getContext('2d');
              cx.fillStyle = '#000'; cx.fillRect(0, 0, cv.width, cv.height);
              cx.drawImage(im, 0, 0, cv.width, cv.height);
              var out = cv.toDataURL('image/jpeg', quals[b]);
              if (out.length <= IMG_SHARED_MAX_CHARS) return res(out);
            } catch (e) {}
          }
        }
        res(null);
      };
      im.onerror = function () { res(null); };
      im.src = dataUrl;
    });
  }
  function applyImgSlot(game, slot, img, where, grade) {
    if (!isAdmin() && canEditImages()) { where = 'device'; grade = 'general'; }
    if (where === 'shared') {
      return fitShared(img.data).then(function (fitted) {
        if (!fitted) return { src: 'shared', count: 0, sent: 0, tooBig: true };
        return applyImgSlotNow(game, slot, { data: fitted, w: img.w, h: img.h, name: img.name }, where, grade);
      });
    }
    return applyImgSlotNow(game, slot, img, where, grade);
  }
  function applyImgSlotNow(game, slot, img, where, grade) {
    var key = imgKeyOf(game, slot);
    var item = { id: nowId(), grade: grade, data: img.data, w: img.w, h: img.h, ts: Date.now(), name: img.name || '그림' };
    if (where === 'device') {
      var rec = imgDev[key] || { key: key, activeId: '', list: [] };
      rec.list = (rec.list || []).slice(-(IMG_MAX_LIST - 1)).concat([item]);
      rec.activeId = item.id;
      imgDev[key] = rec;
      return saveImgDevice(key).then(function () {
        applyGameImg(game);
        return { src: 'device', count: rec.list.length };
      });
    }
    var s = imgShared[key] || { at: 0, activeId: '', list: [] };
    s.list = (s.list || []).slice(-(IMG_MAX_LIST - 1)).concat([item]);
    s.activeId = item.id;
    imgShared[key] = s;
    if (imgDev[key] && imgDev[key].activeId) { imgDev[key].activeId = ''; saveImgDevice(key); }
    var n = publishImg(game, slot);
    applyGameImg(game);
    return Promise.resolve({ src: 'shared', count: s.list.length, sent: n });
  }
  function clearImgSlot(game, slot) {
    var key = imgKeyOf(game, slot);
    if (imgDev[key]) {
      imgDev[key].activeId = '';
      saveImgDevice(key);
    }
    if (imgShared[key]) {
      imgShared[key].activeId = '';
      publishImg(game, slot);
    }
    applyGameImg(game);
  }
  function delImgItem(game, slot, src, id) {
    var key = imgKeyOf(game, slot);
    var rec = src === 'device' ? imgDev[key] : imgShared[key];
    if (!rec) return;
    rec.list = (rec.list || []).filter(function (x) { return x.id !== id; });
    if (rec.activeId === id) rec.activeId = rec.list.length ? rec.list[rec.list.length - 1].id : '';
    if (src === 'device') saveImgDevice(key); else publishImg(game, slot);
    applyGameImg(game);
  }

  /* ── 그림 줄이기 ────────────────────────────────────────── */
  function compress(file) {
    return new Promise(function (res, rej) {
      var url = URL.createObjectURL(file), im = new Image();
      im.onload = function () {
        try {
          var w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
          var s = Math.min(1, MAX_SIDE / Math.max(w, h));
          var cw = Math.max(1, Math.round(w * s)), ch = Math.max(1, Math.round(h * s));
          var cv = DOC.createElement('canvas');
          cv.width = cw; cv.height = ch;
          var cx = cv.getContext('2d');
          cx.fillStyle = '#000'; cx.fillRect(0, 0, cw, ch);
          cx.drawImage(im, 0, 0, cw, ch);
          URL.revokeObjectURL(url);
          res({ data: cv.toDataURL('image/jpeg', QUALITY), w: cw, h: ch });
        } catch (e) { URL.revokeObjectURL(url); rej(e); }
      };
      im.onerror = function () { URL.revokeObjectURL(url); rej(new Error('decode')); };
      im.src = url;
    });
  }

  /* ── 게임 페이지: 배경 적용 ─────────────────────────────── */
  var gameWrap = {};
  function wrapped() { return !!gameWrap.done; }
  function applyToGamePage() {
    if (!PAGE_GAME) return;
    if (isBlocked()) { showBlocked(); return; }
    var g = GAME[PAGE_GAME];
    if (isAdultGame(PAGE_GAME) && !seeAdult()) { showAdultBlock(); return; }
    var url = bgUrlFor(PAGE_GAME);
    if (g.bg === 'cbg') {
      wrapCustomBG();
      if (gameWrap.pending && gameWrap.pending[PAGE_GAME] && url && !gameWrap.customSeen) {
        try { gameWrap.pending[PAGE_GAME](url); } catch (e) {}
      }
    } else if (g.bg === 'body') {
      applyBodyBg(url);
    }
  }
  function wrapCustomBG() {
    var C = root.CustomBG;
    if (!C || C.__pa) return;
    gameWrap.done = true;
    var origUrl = C.activeUrl, origApply = C.applyActive;
    gameWrap.pending = {};
    C.activeUrl = function (g) {
      var u = '';
      try { u = origUrl.call(C, g); } catch (e) { u = ''; }
      if (u) { gameWrap.customSeen = true; return u; }
      return bgUrlFor(g || PAGE_GAME) || '';
    };
    C.applyActive = function (g, cb) {
      var key = g || PAGE_GAME;
      gameWrap.pending[key] = cb;
      return origApply.call(C, g, function (u) {
        if (u) { gameWrap.customSeen = true; if (cb) cb(u); return; }
        var x = bgUrlFor(key);
        if (cb) cb(x || null);
      });
    };
    C.__pa = 1;
  }
  function applyBodyBg(url) {
    var html = DOC.documentElement, body = DOC.body;
    if (!url) {
      if (html.dataset.paBg) { html.style.backgroundImage = ''; html.style.background = ''; delete html.dataset.paBg; }
      return;
    }
    html.dataset.paBg = '1';
    html.style.backgroundImage = 'linear-gradient(rgba(4,7,14,.55),rgba(4,7,14,.72)), url("' + url + '")';
    html.style.backgroundSize = 'cover, cover';
    html.style.backgroundPosition = 'center, center';
    html.style.backgroundAttachment = 'fixed, fixed';
    if (body) body.style.backgroundColor = 'transparent';
  }
  function showAdultBlock() {
    var old = DOC.getElementById('paAdultBlock');
    if (old) return;
    var d = DOC.createElement('div');
    d.id = 'paAdultBlock';
    d.setAttribute('style', 'position:fixed;inset:0;z-index:2147483200;display:flex;align-items:center;justify-content:center;padding:24px;background:radial-gradient(900px 600px at 50% 0%,rgba(177,140,255,.18),transparent 60%),#080b13;color:#eef2ff;font:15px/1.6 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;text-align:center');
    d.innerHTML = '<div style="max-width:330px">'
      + '<div style="font-size:40px;line-height:1">🌙</div>'
      + '<h2 style="margin:12px 0 6px;font-size:20px">성인용으로 지정된 게임이에요</h2>'
      + '<p style="margin:0 0 16px;font-size:13px;color:#9aa6c4">관리자가 성인용으로 지정한 게임입니다.<br>관리자이거나 관리자에게 <b>성인입장 권한</b>을 받은 닉네임만 열 수 있어요.</p>'
      + '<button type="button" id="paAdultHome" style="font:inherit;font-weight:800;color:#0a0d15;border:0;border-radius:14px;padding:12px 18px;cursor:pointer;background:linear-gradient(140deg,#ffcb4d,#ffe9a8)">포털로 돌아가기</button>'
      + '</div>';
    DOC.body.appendChild(d);
    DOC.getElementById('paAdultHome').addEventListener('click', function () { location.href = '../index.html'; });
  }

  function showBlocked() {
    if (DOC.getElementById('paBlocked')) return;
    var d = DOC.createElement('div');
    d.id = 'paBlocked';
    d.setAttribute('style', 'position:fixed;inset:0;z-index:2147483300;display:flex;align-items:center;justify-content:center;padding:24px;background:radial-gradient(900px 600px at 50% 0%,rgba(255,138,92,.16),transparent 60%),#080b13;color:#eef2ff;font:15px/1.6 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;text-align:center');
    d.innerHTML = '<div style="max-width:330px"><div style="font-size:40px;line-height:1">🚫</div>'
      + '<h2 style="margin:12px 0 6px;font-size:20px">접속이 제한된 닉네임입니다</h2>'
      + '<p style="margin:0 0 16px;font-size:13px;color:#9aa6c4">관리자가 이 닉네임의 접속을 잠갔습니다.<br>다른 닉네임으로 바꾸면 이용할 수 있어요.</p>'
      + '</div>';
    DOC.body.appendChild(d);
  }
  function hideBlocked() {
    var d = DOC.getElementById('paBlocked');
    if (d && d.parentNode) d.parentNode.removeChild(d);
  }

  /* ── 포털: 카드 배경·성인용 표시·필터 ───────────────────── */
  var filterMode = 'all';   /* all | general | adult */
  function cardOf(gameId) { return DOC.querySelector('[data-gz-card="' + gameId + '"]'); }
  function paintPortal() {
    var adm = isAdmin(), see = seeAdult();
    syncAdultBoot(see);
    if (isBlocked()) { showBlocked(); return; }
    var btn = DOC.getElementById('gzAdminBtn');
    var editOk = canEditImages();
    if (btn) {
      btn.classList.toggle('on', adm || editOk);
      btn.innerHTML = adm ? '🛡️ 관리자 <b>켜짐</b>' : (editOk ? '🖼️ 이미지 편집' : '🛡️ 관리자');
    }
    var st = DOC.getElementById('gzAdminState');
    if (st) st.textContent = adm ? '관리자 권한 사용 중 — 성인용 공개·배경·그림 관리'
      : (editOk ? '이미지 변경 권한 — 이 기기의 배경·그림을 바꿀 수 있어요' : '');
    var bar = DOC.getElementById('gzFilter');
    if (bar) bar.hidden = !adm;
    GAMES.forEach(function (g) {
      var card = cardOf(g.id);
      if (!card) return;
      var adultGame = isAdultGame(g.id);
      var adultView = adultGame && !see;
      card.hidden = adultView;
      card.classList.toggle('gz-adult', adultGame);
      var badge = card.querySelector('.gzAdultBadge');
      if (adultGame) {
        if (!badge) {
          badge = DOC.createElement('span');
          badge.className = 'gzAdultBadge';
          card.appendChild(badge);
        }
        badge.textContent = adm ? '🌙 성인용' : '';
        badge.hidden = !adm;
      } else if (badge) {
        badge.remove();
      }
      var b = findBg(g.id);
      var old = card.querySelector('.gzCover');
      if (b) {
        if (!old) {
          old = DOC.createElement('img');
          old.className = 'gzCover';
          old.alt = '';
          card.insertBefore(old, card.firstChild);
        }
        if (old.getAttribute('src') !== b.url) old.src = b.url;
        card.classList.add('has-cover');
      } else {
        if (old) old.remove();
        card.classList.remove('has-cover');
      }
    });
    applyFilter();
  }
  /* 성인용 게임 카드는 첫 그림 전부터 숨긴다 — index.html 의 부팅 스크립트가 켜 둔
     'gz-boot' 을 끄고, 캐시된 성인용 목록을 곧바로 display:none 으로 확정한다.
     관리자일 때는 이 규칙을 꺼서 성인용 카드도 목록에 보이게 한다. */
  function syncAdultBoot(adm) {
    var css = '';
    for (var k in (cfg.adultGames || {})) {
      if (!cfg.adultGames[k]) continue;
      css += '[data-gz-card="' + k + '"]{display:none!important}';
    }
    var st = DOC.getElementById('gzAdultBoot');
    if (!st) {
      st = DOC.createElement('style');
      st.id = 'gzAdultBoot';
      (DOC.head || DOC.documentElement).appendChild(st);
    }
    if (st.textContent !== css) st.textContent = css;
    st.disabled = !!adm;
    var h = DOC.documentElement;
    if (h && h.classList && h.classList.contains('gz-boot')) h.classList.remove('gz-boot');
  }
  function applyFilter() {
    var adm = isAdmin(), see = seeAdult();
    GAMES.forEach(function (g) {
      var card = cardOf(g.id);
      if (!card) return;
      var adult = isAdultGame(g.id);
      var show = true;
      if (!see) show = !adult;
      else if (filterMode === 'general') show = !adult;
      else if (filterMode === 'adult') show = adult;
      card.hidden = !show;
    });
    var bar = DOC.getElementById('gzFilter');
    if (bar && adm) {
      Array.prototype.forEach.call(bar.querySelectorAll('[data-pa-filter]'), function (b) {
        b.classList.toggle('on', b.getAttribute('data-pa-filter') === filterMode);
      });
    }
  }
  function paintAll(gameId) {
    if (!isBlocked()) hideBlocked();
    if (IS_PORTAL) paintPortal();
    else if (!gameId || gameId === PAGE_GAME) applyToGamePage();
  }

  /* ── 스타일 ─────────────────────────────────────────────── */
  function css() {
    if (DOC.getElementById('paStyle')) return;
    var s = DOC.createElement('style');
    s.id = 'paStyle';
    s.textContent = [
      '.gzCover{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.30;z-index:0;pointer-events:none}',
      '.card.has-cover::after{opacity:.05}',
      '.card.has-cover .top,.card.has-cover .tags,.card.has-cover .foot{text-shadow:0 1px 8px rgba(0,0,0,.75)}',
      '.gz-adult{border-color:rgba(177,140,255,.5)!important}',
      '.gzAdultBadge{position:absolute;right:12px;top:12px;z-index:4;font-size:10.5px;font-weight:800;letter-spacing:.04em;color:#0a0d15;background:linear-gradient(140deg,#c9a6ff,#efe2ff);border-radius:999px;padding:4px 9px}',
      '.gzAdultBadge[hidden]{display:none}',
      '.admbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:2px}',
      '.admbtn{font:inherit;font-size:12px;font-weight:800;color:#dbe6ff;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:7px 12px;cursor:pointer}',
      '.admbtn b{color:#ffcb4d;font-weight:900}',
      '.admbtn.on{background:linear-gradient(140deg,rgba(177,140,255,.3),rgba(255,203,77,.22));border-color:rgba(255,203,77,.55);color:#fff}',
      '.admstate{font-size:11.5px;color:#8b9ac0}',
      '.gzfilter{display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:10px 12px;border-radius:14px;background:rgba(255,255,255,.04);border:1px dashed rgba(255,255,255,.14)}',
      '.gzfilter[hidden]{display:none}',
      '.gzfilter .lb{font-size:11.5px;font-weight:800;color:#8b9ac0;margin-right:2px}',
      '.gzfilter button{font:inherit;font-size:11.5px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:999px;padding:6px 11px;cursor:pointer}',
      '.gzfilter button.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      /* 관리자 패널 */
      '.paWrap{position:fixed;inset:0;z-index:2147483300;display:flex;align-items:flex-end;justify-content:center;background:rgba(3,5,12,.78);backdrop-filter:blur(6px)}',
      '.paSheet{width:100%;max-width:520px;max-height:92vh;overflow:auto;border-radius:20px 20px 0 0;border:1px solid rgba(255,255,255,.13);border-bottom:0;padding:16px 16px calc(20px + env(safe-area-inset-bottom));background:linear-gradient(180deg,#151d30,#0b111d);color:#eef2ff;font:13.5px/1.5 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;box-shadow:0 -20px 60px rgba(0,0,0,.7)}',
      '.paHead{display:flex;align-items:center;gap:8px;margin-bottom:12px}',
      '.paHead h3{margin:0;font-size:16px;font-weight:900;letter-spacing:-.01em;flex:1 1 auto}',
      '.paX{width:34px;height:34px;flex:0 0 auto;border-radius:50%;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#eef2ff;font-size:14px;cursor:pointer}',
      '.paLbl{font-size:11.5px;font-weight:800;color:#8b9ac0;margin:12px 0 6px;letter-spacing:.02em}',
      '.paTabs{display:flex;gap:5px;margin:0 0 10px}',
      '.paTab{flex:1 1 0;min-width:0;min-height:38px;border-radius:12px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);color:#cbd6f0;font:inherit;font-size:11px;font-weight:900;cursor:pointer;padding:5px 2px;line-height:1.2;letter-spacing:-.04em;white-space:nowrap}',
      '.paTab.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      '.paSel{width:100%;box-sizing:border-box;font:inherit;font-size:13px;font-weight:800;color:#eef2ff;background:rgba(0,0,0,.32);border:1px solid rgba(255,255,255,.18);border-radius:12px;padding:11px 10px;outline:none}',
      '.paNickAdd{display:flex;gap:7px;margin-top:8px}',
      '.paInpX{flex:1 1 auto;min-width:0;box-sizing:border-box;font:inherit;font-size:14px;font-weight:800;color:#eef2ff;background:rgba(0,0,0,.32);border:1px solid rgba(255,255,255,.18);border-radius:11px;padding:10px 11px;outline:none}',
      '.paNickAdd .paGo{flex:0 0 auto;min-height:42px;padding:0 16px}',
      '.paPermList{display:flex;flex-direction:column;gap:8px;margin-top:10px}',
      '.paPerm{border:1px solid rgba(255,255,255,.13);background:rgba(255,255,255,.045);border-radius:12px;padding:9px 10px}',
      '.paPermTop{display:flex;align-items:center;gap:7px;font-size:13.5px}',
      '.paPermTop b{font-weight:900;color:#eef2ff}',
      '.paOwner{font-size:10px;font-weight:800;color:#ffcb4d;background:rgba(255,203,77,.14);border-radius:999px;padding:2px 7px}',
      '.paPermDel{margin-left:auto;width:26px;height:26px;border-radius:50%;border:1px solid rgba(255,255,255,.22);background:rgba(0,0,0,.3);color:#ffb3b3;font-size:12px;cursor:pointer}',
      '.paPermToggles{display:flex;gap:6px;flex-wrap:wrap;margin-top:7px}',
      '.paPermToggles label{display:flex;align-items:center;gap:5px;font-size:11px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12);border-radius:999px;padding:6px 9px;cursor:pointer}',
      '.paPermToggles label.on{border-color:#ffcb4d;background:rgba(255,203,77,.14);color:#fff}',
      '.paPermToggles input{accent-color:#ffcb4d}',
      '.paReset{flex:1 1 auto;min-height:40px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);color:#ffb3b3;font:inherit;font-size:12.5px;font-weight:900;cursor:pointer}',
      '.paChips{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px;-webkit-overflow-scrolling:touch}',
      '.paChip{flex:0 0 auto;font:inherit;font-size:12px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:999px;padding:8px 11px;cursor:pointer;white-space:nowrap}',
      '.paChip.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      '.paPrev{position:relative;margin-top:10px;height:132px;border-radius:14px;overflow:hidden;border:1px solid rgba(255,255,255,.14);background:linear-gradient(150deg,#1b2440,#101728);display:grid;place-items:center}',
      '.paPrev img{width:100%;height:100%;object-fit:cover}',
      '.paPrev .none{font-size:11.5px;color:#8b9ac0;text-align:center;line-height:1.6;padding:0 16px}',
      '.paPrev .tag{position:absolute;left:8px;top:8px;font-size:10px;font-weight:900;border-radius:999px;padding:3px 8px;background:rgba(0,0,0,.6);border:1px solid rgba(255,255,255,.25);color:#ffe7a1}',
      '.paRow{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}',
      '.paFile{position:relative;flex:1 1 150px;display:flex;align-items:center;justify-content:center;gap:7px;min-height:44px;border-radius:12px;cursor:pointer;font-weight:900;font-size:13px;color:#08101f;background:linear-gradient(180deg,#ffe7a1,#f6c561 60%,#e2ac3d)}',
      '.paFile input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}',
      '.paGo{flex:1 1 150px;min-height:44px;border:0;border-radius:12px;font:inherit;font-size:14px;font-weight:900;color:#08101f;background:linear-gradient(180deg,#9ef0c4,#4ee6a8 60%,#2ec98c);cursor:pointer}',
      '.paGo:disabled{opacity:.45}',
      '.paRadio{display:flex;gap:6px;flex-wrap:wrap}',
      '.paRadio label{flex:1 1 120px;display:flex;align-items:center;gap:7px;font-size:12.5px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12);border-radius:12px;padding:10px 11px;cursor:pointer}',
      '.paRadio label.on{border-color:#ffcb4d;background:rgba(255,203,77,.14);color:#fff}',
      '.paRadio input{accent-color:#ffcb4d}',
      '.paGrid{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}',
      '.paItem{position:relative;border-radius:11px;overflow:hidden;border:1px solid rgba(255,255,255,.14);background:#101828;aspect-ratio:3/4;padding:0;cursor:pointer}',
      '.paItem img{width:100%;height:100%;object-fit:cover;display:block}',
      '.paItem.on{outline:2px solid #ffd45c;outline-offset:-2px}',
      '.paItem .g{position:absolute;left:3px;top:3px;font-size:9px;font-weight:900;border-radius:999px;padding:2px 6px;background:rgba(0,0,0,.66);color:#ffe7a1;border:1px solid rgba(255,255,255,.2)}',
      '.paItem .g.adult{color:#e6d4ff;border-color:rgba(177,140,255,.6)}',
      '.paItem .d{position:absolute;right:3px;top:3px;width:22px;height:22px;border-radius:50%;border:1px solid rgba(255,255,255,.3);background:rgba(0,0,0,.62);color:#ffd0d0;font-size:12px;line-height:1;cursor:pointer}',
      '.paItem .now{position:absolute;left:3px;bottom:3px;font-size:9px;font-weight:900;border-radius:999px;padding:2px 6px;background:rgba(0,0,0,.66);color:#9ef0c4}',
      '.paEmpty{grid-column:1/-1;padding:14px 10px;border:1px dashed rgba(255,255,255,.16);border-radius:12px;text-align:center;font-size:11.5px;color:#8b9ac0;line-height:1.6}',
      '.paMsg{min-height:16px;margin-top:8px;font-size:11.5px;font-weight:700;color:#9fb0d6}',
      '.paMsg.bad{color:#ff9a9a}',
      '.paMsg.good{color:#9ef0c4}',
      '.paAdultRow{display:flex;align-items:center;gap:9px;margin-top:12px;padding:11px 12px;border-radius:12px;background:rgba(177,140,255,.1);border:1px solid rgba(177,140,255,.32);font-size:12.5px;font-weight:700;color:#ded0ff}',
      '.paAdultRow input{width:18px;height:18px;accent-color:#b18cff}',
      '.paFoot{display:flex;gap:8px;margin-top:14px}',
      '.paFoot button{flex:1 1 auto;min-height:40px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);color:#dbe6ff;font:inherit;font-size:12.5px;font-weight:800;cursor:pointer}',
      '.paNote{font-size:10.5px;color:#7d89ab;line-height:1.6;margin-top:8px}',
      '.paSets{margin:0 0 10px;padding:11px 12px;border-radius:14px;border:1px solid rgba(177,140,255,.34);background:linear-gradient(150deg,rgba(177,140,255,.14),rgba(255,203,77,.07))}',
      '.paSets h4{margin:0 0 8px;font-size:12.5px;font-weight:900;color:#ffe7a1;display:flex;align-items:center;gap:6px;flex-wrap:wrap}',
      '.paSets h4 .st{margin-left:auto;font-size:10.5px;font-weight:800;color:#9aa6c4}',
      '.paSetBtns{display:flex;gap:7px}',
      '.paSetBtn{flex:1 1 0;min-height:54px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);color:#eef2ff;font:inherit;font-size:12.5px;font-weight:900;cursor:pointer;padding:7px 6px}',
      '.paSetBtn small{font-size:10px;font-weight:700;color:#9aa6c4;text-align:center;line-height:1.3}',
      '.paSetBtn.on{border-color:#ffcb4d;background:linear-gradient(140deg,rgba(255,203,77,.3),rgba(158,240,196,.16));color:#fff}',
      '.paSetBtn.on small{color:#ffe7a1}',
      '.paSetBtn.adt.on{border-color:#b18cff;background:linear-gradient(140deg,rgba(177,140,255,.34),rgba(255,203,77,.12))}',
      '.paSetBtn[disabled]{opacity:.42;cursor:default}',
      '.paCfgRow{display:block;margin-top:10px}',
      '.paCfgRow .paCfgName{display:block;font-size:12px;font-weight:900;color:#ffe7a1;margin-bottom:5px}',
      '.paCfgRow .paChips{flex-wrap:wrap;overflow:visible}',
      '.paCfgRow .paChip{padding:6px 9px;font-size:11px;font-weight:900}',
      '.paSetThumbs{display:flex;gap:5px;margin-top:7px}',
      '.paSetThumbs div{flex:1 1 0;min-width:0}',
      '.paSetThumbs img{width:100%;height:54px;object-fit:cover;border-radius:8px;border:1px solid rgba(255,255,255,.14);display:block}'
    ].join('\n');
    DOC.head.appendChild(s);
  }

  /* ── 로그인 창 ──────────────────────────────────────────── */
  function openLogin() {
    css();
    var old = DOC.getElementById('paLogin');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var nick = currentNick();
    var can = nick === ADMIN_NICK;
    var w = DOC.createElement('div');
    w.className = 'paWrap';
    w.id = 'paLogin';
    w.innerHTML = '<div class="paSheet" style="max-width:380px;border-radius:20px;border-bottom:1px solid rgba(255,255,255,.13);padding-bottom:20px">'
      + '<div class="paHead"><h3>🛡️ 관리자 로그인</h3><button class="paX" type="button" id="paLoginX" aria-label="닫기">✕</button></div>'
      + '<p style="margin:0 0 8px;font-size:12px;color:#9aa6c4;line-height:1.6">관리자는 <b>닉네임 ‘석호’</b>와 <b>관리자 암호</b>가 모두 맞아야 열립니다.<br>한 번 로그인하면 <b>로그아웃하기 전까지</b> 이 기기에서 권한이 유지돼요.</p>'
      + '<div style="margin:0 0 10px;font-size:11.5px;font-weight:800;color:' + (can ? '#9ef0c4' : '#ff9a9a') + '">'
      + (can ? '✔ 지금 닉네임: 석호 — 관리자 조건을 만족합니다'
        : '✖ 지금 닉네임: ' + (nick ? esc(nick) : '(없음)') + ' — 닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.') + '</div>'
      + '<input class="paInp" id="paPw" type="password" inputmode="text" autocomplete="current-password" placeholder="관리자 암호"'
      + (can ? '' : ' disabled')
      + ' style="width:100%;box-sizing:border-box;font:inherit;font-size:16px;font-weight:800;text-align:center;color:#eef2ff;background:rgba(0,0,0,.32);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:13px 12px;outline:none">'
      + '<div class="paMsg bad" id="paLoginErr">' + (can ? '' : '닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.') + '</div>'
      + '<button class="paGo" id="paLoginGo" type="button" style="width:100%;margin-top:6px"' + (can ? '' : ' disabled') + '>로그인</button>'
      + '</div>';
    DOC.body.appendChild(w);
    var inp = DOC.getElementById('paPw'), err = DOC.getElementById('paLoginErr'), go = DOC.getElementById('paLoginGo');
    setTimeout(function () { try { if (can) inp.focus(); } catch (e) {} }, 80);
    function submit() {
      if (go.disabled) return;
      go.disabled = true; err.textContent = '확인 중…';
      loginDetail(inp.value).then(function (r) {
        if (!r.ok) {
          err.textContent = r.error === 'nick'
            ? '닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.'
            : '암호가 맞지 않습니다.';
          go.disabled = false; try { inp.select(); } catch (e) {}
          return;
        }
        if (w.parentNode) w.parentNode.removeChild(w);
        paintAll();
        openPanel();
      });
    }
    go.addEventListener('click', submit);
    DOC.getElementById('paLoginX').addEventListener('click', function () { if (w.parentNode) w.parentNode.removeChild(w); });
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
    w.addEventListener('click', function (e) { if (e.target === w) w.parentNode.removeChild(w); });
  }

  /* ── 관리자 패널 ────────────────────────────────────────── */
  var panelGame = GAMES[0].id;
  var panelTab = 'bg';       /* bg | img */
  var panelSlot = '';        /* 이미지 탭에서 고른 슬롯 id */
  var pending = null;        /* 배경 { data, w, h, name } */
  var imgPending = null;     /* 이미지 슬롯 { data, w, h, name } */
  var setPick = 'adult';     /* 이미지 셋 — 마지막으로 고른 셋 */
  function openPanel() {
    if (!isAdmin() && !canEditImages()) { openLogin(); return; }
    css();
    var old = DOC.getElementById('paPanel');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var w = DOC.createElement('div');
    w.className = 'paWrap';
    w.id = 'paPanel';
    DOC.body.appendChild(w);
    renderPanel();
    w.addEventListener('click', function (e) { if (e.target === w) closePanel(); });
  }
  function closePanel() {
    pending = null;
    try { if (window.PortalMonitor && window.PortalMonitor.dashboard) window.PortalMonitor.dashboard.unmount(); } catch (e) {}
    var w = DOC.getElementById('paPanel');
    if (w && w.parentNode) w.parentNode.removeChild(w);
  }
  function renderPanel() {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    try { if (window.PortalMonitor && window.PortalMonitor.dashboard) window.PortalMonitor.dashboard.unmount(); } catch (e) {}
    var g = GAME[panelGame] || GAMES[0];
    var adm = isAdmin();
    if (!adm && (panelTab === 'nick' || panelTab === 'mon')) panelTab = 'bg';
    var devRec = dev[g.id] || (dev[g.id] = { game: g.id, activeId: '', list: [] });
    var shRec = shared.games[g.id] || (shared.games[g.id] = { at: 0, activeId: '', list: [] });
    var curDev = pick(devRec.list, devRec.activeId);
    var curSh = pick(shRec.list, shRec.activeId);
    var bg = findBg(g.id);
    var chips = GAMES.map(function (x) {
      return '<button type="button" class="paChip' + (x.id === g.id ? ' on' : '') + '" data-pa-game="' + x.id + '">' + x.icon + ' ' + esc(x.name) + '</button>';
    }).join('');
    var items = [];
    listForDev(g.id).forEach(function (it) {
      items.push('<button type="button" class="paItem' + (devRec.activeId === it.id ? ' on' : '') + '" data-pa-dev="' + it.id + '">'
        + '<img alt="" src="' + it.data + '">'
        + '<span class="g' + (it.grade === 'adult' ? ' adult' : '') + '">' + (it.grade === 'adult' ? '성인' : '일반') + ' · 나</span>'
        + (devRec.activeId === it.id ? '<span class="now">적용 중</span>' : '')
        + '<span class="d" role="button" aria-label="삭제" data-pa-deldev="' + it.id + '">✕</span></button>');
    });
    listFor(g.id, 'shared').forEach(function (it) {
      items.push('<button type="button" class="paItem' + (shRec.activeId === it.id && !curDev ? ' on' : '') + '" data-pa-sh="' + it.id + '">'
        + '<img alt="" src="' + it.data + '">'
        + '<span class="g' + (it.grade === 'adult' ? ' adult' : '') + '">' + (it.grade === 'adult' ? '성인' : '일반') + ' · 모두</span>'
        + (shRec.activeId === it.id && !curDev ? '<span class="now">적용 중</span>' : '')
        + '<span class="d" role="button" aria-label="삭제" data-pa-delsh="' + it.id + '">✕</span></button>');
    });
    if (!items.length) items.push('<div class="paEmpty">아직 올린 배경이 없습니다.<br>아래에서 사진을 골라 [적용]을 누르면 바로 바뀝니다.</div>');
    var imgHtml = imgPanelHtml(g);

    w.innerHTML = '<div class="paSheet">'
      + '<div class="paHead"><h3>' + (adm ? (panelTab === 'mon' ? '📊 접속 모니터' : '🛡️ 관리자 — 배경·게임 그림') : '🖼️ 이미지 편집') + '</h3><button class="paX" type="button" id="paClose" aria-label="닫기">✕</button></div>'
      + (adm && panelTab !== 'nick' && panelTab !== 'mon' ? setPanelHtml(g.id) : '')
      + (adm && panelTab !== 'mon' ? undoPanelHtml() : '')
      + '<div class="paTabs">'
      + '<button type="button" class="paTab' + (panelTab === 'bg' ? ' on' : '') + '" data-pa-tab="bg">🖼️ 배경</button>'
      + '<button type="button" class="paTab' + (panelTab === 'img' ? ' on' : '') + '" data-pa-tab="img">🎴 게임 그림</button>'
      + (adm ? '<button type="button" class="paTab' + (panelTab === 'nick' ? ' on' : '') + '" data-pa-tab="nick">👥 닉네임</button>' : '')
      + (adm ? '<button type="button" class="paTab' + (panelTab === 'mon' ? ' on' : '') + '" data-pa-tab="mon">📊 접속 모니터</button>' : '')
      + '</div>'
      + '<div id="paGamePick"' + ((panelTab === 'nick' || panelTab === 'mon') ? ' hidden' : '') + '>'
      + '<div class="paLbl">게임 고르기</div>'
      + '<div class="paChips">' + chips + '</div>'
      + '</div>'
      + '<div id="paBgPane"' + (panelTab === 'bg' ? '' : ' hidden') + '>'
      + '<div class="paPrev">'
      + (bg ? '<img alt="" src="' + bg.url + '"><span class="tag">' + (bg.grade === 'adult' ? '🌙 성인용' : '일반용') + ' · ' + (bg.src === 'device' ? '나에게' : bg.src === 'set' ? '이미지 셋' : '모두에게') + '</span>'
        : '<div class="none">' + esc(g.name) + '에 적용 중인 관리자 배경이 없습니다.<br>기본 배경으로 동작해요.</div>')
      + '</div>'
      + '<div class="paRow">'
      + '<label class="paFile">📷 사진 고르기<input type="file" accept="image/*" id="paFile" multiple></label>'
      + '<button class="paGo" id="paApply" type="button"' + (pending ? '' : ' disabled') + '>적용</button>'
      + '</div>'
      + '<div class="paMsg" id="paMsg">' + (pending ? '고른 사진: ' + esc(pending.name) + ' — 적용 대상을 고르고 [적용]을 누르세요' : '') + '</div>'
      + (adm ? '<div class="paLbl">적용 대상</div>'
        + '<div class="paRadio" id="paWhere">'
        + '<label class="on"><input type="radio" name="paWhere" value="device" checked> 📱 나에게 <span style="font-size:10.5px;color:#8b9ac0">(이 기기만)</span></label>'
        + '<label><input type="radio" name="paWhere" value="shared"> 🌐 모두에게 <span style="font-size:10.5px;color:#8b9ac0">(공용)</span></label>'
        + '</div>'
        + '<div class="paLbl">공개 등급</div>'
        + '<div class="paRadio" id="paGrade">'
        + '<label class="on"><input type="radio" name="paGrade" value="general" checked> 일반용 <span style="font-size:10.5px;color:#8b9ac0">(누구나)</span></label>'
        + '<label><input type="radio" name="paGrade" value="adult"> 🌙 성인용 <span style="font-size:10.5px;color:#8b9ac0">(관리자만)</span></label>'
        + '</div>'
        : '<div class="paNote">이미지 변경 권한으로는 <b>이 기기(나에게)</b> 그림만 바꿀 수 있습니다.</div>')
      + '<div class="paLbl">보관된 배경 (' + esc(g.name) + ')</div>'
      + '<div class="paGrid">' + items.join('') + '</div>'
      + '</div>'
      + '<div id="paImgPane"' + (panelTab === 'img' ? '' : ' hidden') + '>' + imgHtml + '</div>'
      + (adm ? '<div id="paNickPane"' + (panelTab === 'nick' ? '' : ' hidden') + '>' + nickPanelHtml() + '</div>' : '')
      + (adm ? '<div id="paMonPane"' + (panelTab === 'mon' ? '' : ' hidden') + '><div id="paMonHost"></div></div>' : '')
      + (adm && panelTab !== 'nick' && panelTab !== 'mon' ? '<div class="paAdultRow"><input type="checkbox" id="paAdultGame"' + (isAdultGame(g.id) ? ' checked' : '') + '>'
        + '<span>이 게임을 <b>성인용</b>으로 지정 — 일반 사용자에게 카드가 숨고 주소로 들어와도 잠깁니다</span></div>' : '')
      + '<div class="paFoot"><button type="button" id="paLogout">' + (adm ? '관리자 로그아웃' : '닫기') + '</button></div>'
      + '<div class="paNote">[🎴 게임 그림] 탭에서는 배경 말고 화투패·카드 뒷면·릴 심볼·퍼즐 그림·편지지 디자인 같은 그림도 바꿀 수 있습니다.<br>' + (g.bg === 'portal' ? '이 게임은 종이 화면이라 게임 안에는 배경을 깔지 않고 포털 카드에만 적용됩니다.'
        : g.bg === 'body' ? '이 게임은 페이지 배경으로 적용됩니다(게임 화면이 덮으면 안 보일 수 있어요).'
          : '게임 안에서는 [내 사진 배경]이 없을 때 관리자 배경이 먼저 보입니다.') + '<br>“나에게”는 이 기기 IndexedDB에만 저장되고, “모두에게”는 공용 보존 메시지로 모든 기기에 전달됩니다.</div>'
      + '</div>';

    DOC.getElementById('paClose').addEventListener('click', closePanel);
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-game]'), function (b) {
      b.addEventListener('click', function () { panelGame = b.getAttribute('data-pa-game'); pending = null; imgPending = null; panelSlot = ''; renderPanel(); });
    });
    var file = DOC.getElementById('paFile');
    file.addEventListener('change', function () {
      var f = file.files && file.files[0];
      file.value = '';
      if (!f) return;
      say('사진 준비 중…');
      compress(f).then(function (out) {
        pending = { data: out.data, w: out.w, h: out.h, name: (f.name || '사진').slice(0, 30) };
        renderPanel();
        var m = DOC.getElementById('paMsg');
        if (m) m.textContent = '고른 사진: ' + pending.name + ' — 적용 대상을 고르고 [적용]을 누르세요';
      }).catch(function () { say('이 사진은 브라우저가 열지 못했어요 (HEIC 등) — JPG로 바꿔 주세요', 'bad'); });
    });
    if (pending) {
      var ap = DOC.getElementById('paApply');
      if (ap) ap.disabled = false;
    }
    Array.prototype.forEach.call(w.querySelectorAll('#paWhere label, #paGrade label'), function (lb) {
      lb.addEventListener('click', function () {
        var box = lb.parentNode;
        Array.prototype.forEach.call(box.querySelectorAll('label'), function (x) { x.classList.remove('on'); });
        lb.classList.add('on');
      });
    });
    var applyBtn = DOC.getElementById('paApply');
    applyBtn.addEventListener('click', function () {
      if (!pending) { say('먼저 사진을 골라 주세요', 'bad'); return; }
      var where = (w.querySelector('input[name=paWhere]:checked') || {}).value || 'device';
      var grade = (w.querySelector('input[name=paGrade]:checked') || {}).value || 'general';
      var img = pending;
      pending = null;
      renderPanel();
      applyBg(g.id, img, where, grade);
    });
    w.querySelectorAll('[data-pa-dev]');
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-dev]'), function (b) {
      b.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-pa-deldev')) return;
        devRec.activeId = b.getAttribute('data-pa-dev');
        saveDevice(g.id).then(function () { paintAll(g.id); renderPanel(); say('이 기기에서 적용했습니다', 'good'); });
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-sh]'), function (b) {
      b.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-pa-delsh')) return;
        shRec.activeId = b.getAttribute('data-pa-sh');
        shared.games[g.id] = shRec;
        publishBg(g.id);
        paintAll(g.id); renderPanel(); say('모두에게 적용했습니다', 'good');
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-deldev]'), function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        delBg(g.id, 'device', b.getAttribute('data-pa-deldev'));
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-delsh]'), function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        delBg(g.id, 'shared', b.getAttribute('data-pa-delsh'));
      });
    });
    var adultChk = DOC.getElementById('paAdultGame');
    if (adultChk) adultChk.addEventListener('change', function () {
      var on = this.checked;
      if (on) cfg.adultGames[g.id] = 1; else delete cfg.adultGames[g.id];
      publishCfg();
      paintAll();
      say(on ? '이 게임을 성인용으로 지정했습니다 — 일반 사용자에게는 숨겨집니다' : '일반용으로 되돌렸습니다 — 누구나 볼 수 있습니다', 'good');
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-tab]'), function (b) {
      b.addEventListener('click', function () {
        panelTab = b.getAttribute('data-pa-tab');
        var sheet = w.querySelector('.paSheet'), top = sheet ? sheet.scrollTop : 0;
        renderPanel();
        var s2 = DOC.querySelector('#paPanel .paSheet');
        if (s2) s2.scrollTop = top;
      });
    });
    wireImgPanel(g);
    if (adm) { wireSetPanel(g); wireNickPanel(); wireUndoPanel(); }
    if (adm && panelTab === 'mon') wireMonPanel();
    DOC.getElementById('paLogout').addEventListener('click', function () { if (isAdmin()) logout(); else closePanel(); });
  }
  /* ── 🎨 이미지 셋 패널 ────────────────────────────────────── */
  function setPanelHtml(gameId) {
    var def = SETS[gameId];
    var L = setLayer(gameId);
    var whereTxt = !L ? '' : (L.src === 'device' ? ' · 나에게' : ' · 모두에게');
    var stat = !L ? '지금: 기본 그림' : (L.adult ? '지금: 🌙 성인용' + whereTxt : '지금: 🌿 일반용' + whereTxt);
    var pk = (setPick === 'adult' && def && !def.adult) ? 'general' : setPick;
    var genLabel = (def && def.general && def.general.label) || '기본 그림';
    var adt = (def && def.adult) || null;
    var pkDef = def ? def[pk] : null;
    var thumbs = '';
    if (pk === 'adult' && adt) {
      thumbs = '<div class="paSetThumbs">' + setSampleUrls(gameId, 'adult', 3).map(function (u) {
        return '<div><img alt="" src="' + u + '"></div>';
      }).join('') + '</div>';
    }
    if (!def) {
      return '<div class="paSets" id="paSets"><h4>🎨 이미지 셋 한 번에 적용<span class="st" id="paSetStat">' + esc(stat) + '</span></h4>'
        + '<div class="paNote" style="margin-top:0">이 게임은 일반용·성인용 두 벌로 만든 그림 셋이 없습니다. [전체 게임에 적용]은 셋이 있는 게임(777·7포커·Match3 두 판)에만 들어갑니다.</div>'
        + '<div class="paRadio" id="paSetWhere" style="margin-top:8px">'
        + '<label class="on"><input type="radio" name="paSetWhere" value="device" checked> 📱 나에게</label>'
        + '<label><input type="radio" name="paSetWhere" value="shared"> 🌐 모두에게</label></div>'
        + '<div class="paRow"><button class="paGo" id="paSetThis" type="button" disabled>이 게임에 적용</button>'
        + '<button class="paGo" id="paSetAll" type="button">전체 게임에 적용</button></div>'
        + '<div class="paMsg" id="paSetMsg"></div></div>';
    }
    return '<div class="paSets" id="paSets">'
      + '<h4>🎨 이미지 셋 한 번에 적용<span class="st" id="paSetStat">' + esc(stat) + '</span></h4>'
      + '<div class="paSetBtns">'
      + '<button type="button" class="paSetBtn' + (pk === 'general' ? ' on' : '') + '" data-pa-set="general">🌿 일반용<small>' + esc(genLabel) + '</small></button>'
      + '<button type="button" class="paSetBtn adt' + (pk === 'adult' ? ' on' : '') + '"' + (adt ? '' : ' disabled') + ' data-pa-set="adult">🌙 성인용<small>' + esc(adt ? adt.label : '이 게임은 없음') + '</small></button>'
      + '</div>'
      + thumbs
      + (pkDef && pkDef.desc ? '<div class="paNote" style="margin-top:6px">' + esc(pkDef.desc) + (pk === 'adult' ? ' — 관리자·성인입장 권한자에게만 보입니다' : '') + '</div>' : '')
      + '<div class="paRadio" id="paSetWhere" style="margin-top:8px">'
      + '<label class="on"><input type="radio" name="paSetWhere" value="device" checked> 📱 나에게</label>'
      + '<label><input type="radio" name="paSetWhere" value="shared"> 🌐 모두에게</label>'
      + '</div>'
      + '<div class="paRow"><button class="paGo" id="paSetThis" type="button">이 게임에 적용</button>'
      + '<button class="paGo" id="paSetAll" type="button">셋 있는 게임 모두</button></div>'
      + '<div class="paMsg" id="paSetMsg"></div></div>';
  }
  /* ── 🙏 무르기 횟수 – 게임 설정 패널 ────────────────── */
  function undoPanelHtml() {
    function chips(gameId) {
      var cur = undoOf(gameId);
      return UNDO_CHOICES.map(function (v) {
        return '<button type="button" class="paChip' + (cur === v ? ' on' : '') + '" data-pa-undo="' + gameId + '" data-pa-undov="' + v + '">' + undoLabel(v) + '</button>';
      }).join('');
    }
    return '<div class="paSets" id="paUndoCfg">'
      + '<h4>🙏 무르기 횟수<span class="st">장기 ' + undoLabel(undoOf('janggi')) + ' · 오목 ' + undoLabel(undoOf('omok')) + '</span></h4>'
      + '<div class="paNote" style="margin-top:0">대국 중 [🙏 무르기]로 되돌릴 수 있는 횟수입니다(사람마다 · 한 판 기준). 0회면 버튼이 잠기고, 무제한은 횟수 제한 없이 청할 수 있습니다.</div>'
      + '<div class="paCfgRow"><span class="paCfgName">♟️ 한판 장기</span><div class="paChips">' + chips('janggi') + '</div></div>'
      + '<div class="paCfgRow"><span class="paCfgName">⚫ 한판 오목</span><div class="paChips">' + chips('omok') + '</div></div>'
      + '<div class="paMsg" id="paUndoMsg"></div>'
      + '</div>';
  }
  function wireUndoPanel() {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-undo]'), function (b) {
      b.addEventListener('click', function () {
        var game = b.getAttribute('data-pa-undo');
        var v = parseInt(b.getAttribute('data-pa-undov'), 10);
        if (!isFinite(v)) v = UNDO_DEFAULT;
        setUndo(game, v);
        var sheet = w.querySelector('.paSheet'), top = sheet ? sheet.scrollTop : 0;
        renderPanel();
        var s2 = DOC.querySelector('#paPanel .paSheet');
        if (s2) s2.scrollTop = top;
        var m = DOC.getElementById('paUndoMsg');
        if (m) {
          m.className = 'paMsg good';
          m.textContent = (game === 'janggi' ? '♟️ 한판 장기' : '⚫ 한판 오목') + ' 무르기 ' + undoLabel(v)
            + ' — 다음 대국부터 적용됩니다(진행 중인 대국은 그대로).';
        }
      });
    });
  }

  function wireSetPanel(g) {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    function keepScroll(fn) {
      var sheet = w.querySelector('.paSheet'), top = sheet ? sheet.scrollTop : 0;
      fn();
      var s2 = DOC.querySelector('#paPanel .paSheet');
      if (s2) s2.scrollTop = top;
    }
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-set]'), function (b) {
      b.addEventListener('click', function () {
        setPick = b.getAttribute('data-pa-set');
        keepScroll(renderPanel);
        var m = DOC.getElementById('paSetMsg');
        if (m) {
          m.className = 'paMsg';
          m.textContent = (setPick === 'adult' ? '🌙 성인용' : '🌿 일반용') + ' 셋을 골랐습니다 — 대상을 고르고 [이 게임에 적용]을 누르세요';
        }
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('#paSetWhere label'), function (lb) {
      lb.addEventListener('click', function () {
        var box = lb.parentNode;
        Array.prototype.forEach.call(box.querySelectorAll('label'), function (x) { x.classList.remove('on'); });
        lb.classList.add('on');
      });
    });
    function doSet(ids) {
      var where = (DOC.querySelector('#paSetWhere input:checked') || {}).value || 'device';
      var pick = setPick, msg;
      if (pick === 'adult' && !(SETS[g.id] && SETS[g.id].adult)) { msg = '이 게임에는 성인용 셋이 없습니다'; }
      else if (!ids.length) { msg = '셋이 있는 게임이 없습니다'; }
      else {
        var n = applyImageSet(pick, ids, where);
        var label = (pick === 'adult' ? '🌙 성인용' : '🌿 일반용') + ' 셋을 ' + (where === 'shared' ? '모두에게' : '나에게') + ' 적용했습니다';
        msg = (pick === 'adult' ? label + ' — 관리자·성인입장 권한자에게만 보입니다' : label + ' — 누구나 기본 그림을 봅니다');
        if (where === 'shared' && !n) msg = '공용 저장소에 연결하지 못했습니다 — 잠시 뒤 다시 시도해 주세요';
      }
      keepScroll(renderPanel);
      var m = DOC.getElementById('paSetMsg');
      if (m) { m.className = 'paMsg' + (msg.indexOf('못했') >= 0 || msg.indexOf('없습니다') >= 0 ? ' bad' : ' good'); m.textContent = msg; }
    }
    var one = DOC.getElementById('paSetThis'), all = DOC.getElementById('paSetAll');
    if (one) one.addEventListener('click', function () { doSet([g.id]); });
    if (all) all.addEventListener('click', function () { doSet(gamesWithSet(setPick === 'adult' ? 'adult' : 'general')); });
  }
  function imgPanelHtml(g) {
    var def = IMG_SLOTS[g.id];
    if (!def || !def.cats.length) {
      return '<div class="paEmpty">' + esc(g.name) + '은(는) 그림 파일을 쓰지 않습니다.<br>[🖼️ 배경] 탭에서 페이지 배경을 바꿀 수 있어요.</div>';
    }
    var all = [];
    def.cats.forEach(function (c) { c.slots.forEach(function (sl) { all.push({ id: sl.id }); }); });
    if (!panelSlot || !all.some(function (x) { return x.id === panelSlot; })) panelSlot = all[0].id;
    var opts = def.cats.map(function (c) {
      return '<optgroup label="' + esc(c.name) + '">' + c.slots.map(function (sl) {
        return '<option value="' + esc(sl.id) + '"' + (sl.id === panelSlot ? ' selected' : '') + '>' + esc(sl.name) + '</option>';
      }).join('') + '</optgroup>';
    }).join('');
    var slotName = '';
    def.cats.forEach(function (c) { c.slots.forEach(function (sl) { if (sl.id === panelSlot) slotName = sl.name; }); });
    var cur = null, srcName = '';
    var d = isAdmin() ? imgFind(g.id, panelSlot, 'device') : null;
    if (d) { cur = d; srcName = '나에게'; }
    if (!cur) {
      var shh = imgFind(g.id, panelSlot, 'shared');
      if (shh && (isAdmin() || (shh.grade || 'general') !== 'adult')) { cur = shh; srcName = '모두에게'; }
    }
    var its = imgItems(g.id, panelSlot).filter(function (x) { return isAdmin() || (x.item.grade || 'general') !== 'adult'; });
    var grid = its.map(function (x) {
      var it = x.item;
      return '<button type="button" class="paItem' + (cur && cur.id === it.id ? ' on' : '') + '" data-pa-img="' + it.id + '" data-pa-imgsrc="' + x.src + '">'
        + '<img alt="" src="' + it.data + '">'
        + '<span class="g' + (it.grade === 'adult' ? ' adult' : '') + '">' + (it.grade === 'adult' ? '성인' : '일반') + ' · ' + (x.src === 'device' ? '나' : '모두') + '</span>'
        + '<span class="d" role="button" aria-label="삭제" data-pa-delimg="' + it.id + '" data-pa-delimgsrc="' + x.src + '">✕</span></button>';
    }).join('');
    if (!grid) grid = '<div class="paEmpty">이 그림에 올린 관리자 그림이 없습니다.<br>기본 그림으로 동작해요.</div>';
    return '<div class="paPrev">'
      + (cur ? '<img alt="" src="' + cur.data + '"><span class="tag">' + (cur.grade === 'adult' ? '🌙 성인용' : '일반용') + ' · ' + srcName + '</span>'
        : '<div class="none"><b>' + esc(slotName) + '</b> — 아직 관리자 그림이 없습니다.<br>기본 그림으로 동작해요.</div>')
      + '</div>'
      + '<div class="paLbl">바꿀 그림 고르기</div>'
      + '<select class="paSel" id="paSlotSel">' + opts + '</select>'
      + '<div class="paRow">'
      + '<label class="paFile">📷 그림 고르기<input type="file" accept="image/*" id="paImgFile"></label>'
      + '<button class="paGo" id="paImgApply" type="button"' + (imgPending ? '' : ' disabled') + '>적용</button>'
      + '</div>'
      + '<div class="paMsg" id="paImgMsg">' + (imgPending ? '고른 그림: ' + esc(imgPending.name) + ' — 적용 대상을 고르고 [적용]을 누르세요' : '') + '</div>'
      + (isAdmin() ? '<div class="paLbl">적용 대상</div>'
        + '<div class="paRadio" id="paImgWhere">'
        + '<label class="on"><input type="radio" name="paImgWhere" value="device" checked> 📱 나에게 <span style="font-size:10.5px;color:#8b9ac0">(이 기기만)</span></label>'
        + '<label><input type="radio" name="paImgWhere" value="shared"> 🌐 모두에게 <span style="font-size:10.5px;color:#8b9ac0">(공용)</span></label>'
        + '</div>'
        + '<div class="paLbl">공개 등급</div>'
        + '<div class="paRadio" id="paImgGrade">'
        + '<label class="on"><input type="radio" name="paImgGrade" value="general" checked> 일반용 <span style="font-size:10.5px;color:#8b9ac0">(누구나)</span></label>'
        + '<label><input type="radio" name="paImgGrade" value="adult"> 🌙 성인용 <span style="font-size:10.5px;color:#8b9ac0">(관리자만)</span></label>'
        + '</div>'
        : '<div class="paNote">이미지 변경 권한으로는 <b>이 기기(나에게)</b> 그림만 바꿀 수 있습니다.</div>')
      + '<div class="paRow"><button class="paReset" type="button" id="paImgClear">이 그림 초기화 (기본으로)</button></div>'
      + aiGenHtml(g, panelSlot)
      + '<div class="paLbl">보관된 그림 — ' + esc(slotName) + '</div>'
      + '<div class="paGrid">' + grid + '</div>'
      + '<div class="paNote">게임을 새로 열면 바로 보입니다. 켜 둔 게임 화면에는 저장과 동시에 다시 그리도록 알려 줍니다.</div>';
  }

  /* ── ✨ 무료 AI로 그림 생성 (피클 크레딧 0) ─────────────────────
     슬롯에 쓸 그림을 무료 이미지 생성 서비스로 만든다. 브라우저가 직접 호출하므로
     서버·API 키·크레딧이 들지 않는다.
       · Pollinations.ai — 키 없이 바로. 빠르지만 짧은 시간에 여러 장이면 402/429 로 막힌다.
       · AI Horde      — 익명 키 0000000000. 대기열이 있어 40~50초쯤 걸리지만 제한이 없다.
       · 자동          — Pollinations 먼저, 막히면 AI Horde 로 넘어간다.
     만든 그림은 사진 업로드와 똑같이 [적용 대상(나에게/모두에게)]·[공개 등급(일반용/성인용)]을 따른다. */
  var aiGen = { engine: 'auto', busy: false, data: '', w: 0, h: 0 };
  var AI_KO = [
    ['운동복', 'sporty athletic tracksuit'], ['트레이닝복', 'tracksuit'], ['한복', 'elegant hanbok dress'],
    ['비키니', 'bikini swimsuit'], ['수영복', 'swimsuit'], ['교복', 'school uniform'], ['드레스', 'evening dress'],
    ['갑옷', 'fantasy armor'], ['정장', 'business suit'], ['코트', 'long coat'], ['원피스', 'one-piece dress'],
    ['해변', 'sunny beach'], ['바다', 'ocean'], ['밤', 'night'], ['숲', 'forest'], ['성', 'castle'],
    ['고양이', 'cat'], ['강아지', 'puppy'], ['벚꽃', 'cherry blossom'], ['노을', 'sunset glow'],
    ['겨울', 'winter snow'], ['가을', 'autumn leaves'], ['우주', 'outer space'], ['도시', 'city skyline'],
    ['미소녀', 'beautiful young woman'], ['여성', 'woman'], ['초상화', 'portrait'], ['전신', 'full body']
  ];
  /* 한글 주요 키워드를 영문 프롬프트로 보강한다 — 한국어만 넣어도 그림이 제대로 나오게. */
  function aiPromptOf(text, slotName) {
    var t = (text || '').trim(), add = [];
    for (var i = 0; i < AI_KO.length; i++) {
      if (t.indexOf(AI_KO[i][0]) >= 0) { add.push(AI_KO[i][1]); t = t.split(AI_KO[i][0]).join(' '); }
    }
    t = t.replace(/[\uAC00-\uD7A3]+/g, ' ').replace(/\s+/g, ' ').trim();
    var parts = [];
    if (t) parts.push(t);
    if (add.length) parts.push(add.join(', '));
    parts.push('high quality, detailed, soft studio lighting, no text, no watermark');
    return parts.join(', ');
  }
  function aiEngineOf() {
    var s = DOC.getElementById('paAiEngine');
    return (s && s.value) || 'auto';
  }
  function aiStatus(msg, kind) {
    var m = DOC.getElementById('paAiMsg');
    if (m) { m.className = 'paMsg' + (kind ? ' ' + kind : ''); m.textContent = msg; }
  }
  function aiBusy(on) {
    aiGen.busy = on;
    var b = DOC.getElementById('paAiGo');
    if (b) { b.disabled = on; b.textContent = on ? '⏳ 생성 중…' : '✨ 생성하기'; }
  }
  function blobToDataUrl(blob) {
    return new Promise(function (res, rej) {
      var fr = new FileReader();
      fr.onload = function () { res(String(fr.result || '')); };
      fr.onerror = function () { rej(new Error('그림을 읽지 못했습니다')); };
      fr.readAsDataURL(blob);
    });
  }
  function aiPollinations(prompt) {
    var seed = Math.floor(Math.random() * 1e9);
    var u = 'https://image.pollinations.ai/prompt/' + encodeURIComponent(prompt) +
      '?width=768&height=1024&nologo=true&seed=' + seed;
    return fetch(u, { method: 'GET', mode: 'cors', cache: 'no-store' }).then(function (r) {
      if (!r.ok) { var e = new Error('Pollinations ' + r.status); e.status = r.status; throw e; }
      return r.blob();
    }).then(blobToDataUrl);
  }
  function aiHordePoll(id, tries) {
    tries = tries || 0;
    if (tries > 60) return Promise.reject(new Error('AI Horde 시간 초과'));
    return fetch('https://aihorde.net/api/v2/generate/check/' + id).then(function (r) { return r.json(); }).then(function (st) {
      if (st && st.done) {
        return fetch('https://aihorde.net/api/v2/generate/status/' + id).then(function (r) { return r.json(); }).then(function (s) {
          var g = (s && s.generations && s.generations[0]) || null;
          if (!g || !g.img) throw new Error('AI Horde 결과 없음');
          return 'data:image/webp;base64,' + g.img;
        });
      }
      var wait = st && st.wait_time ? Math.min(6000, Math.max(1500, st.wait_time * 120)) : 2500;
      aiStatus('AI Horde 대기 중… (앞에 ' + ((st && st.queue_position) || 0) + '건)');
      return new Promise(function (res) { setTimeout(res, wait); }).then(function () { return aiHordePoll(id, tries + 1); });
    });
  }
  function aiHorde(prompt) {
    var body = {
      prompt: prompt + ' ### negative prompt: text, watermark, logo, low quality, blurry, deformed',
      params: { width: 512, height: 768, steps: 26, n: 1, sampler_name: 'k_euler' },
      nsfw: false, censor_nsfw: true, models: ['stable_diffusion']
    };
    return fetch('https://aihorde.net/api/v2/generate/async', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'apikey': '0000000000',
        'Client-Agent': 'hanpan-portal-admin:1.0:portal'
      },
      body: JSON.stringify(body)
    }).then(function (r) { return r.json(); }).then(function (j) {
      if (!j || !j.id) throw new Error((j && j.message) || 'AI Horde 요청 실패');
      return aiHordePoll(j.id);
    });
  }
  function aiShow(data) {
    aiGen.data = data;
    var box = DOC.getElementById('paAiPrevBox'), im = DOC.getElementById('paAiPrev');
    if (im && data) im.src = data;
    if (box) box.hidden = !data;
    if (data) {
      var probe = new Image();
      probe.onload = function () { aiGen.w = probe.naturalWidth || 0; aiGen.h = probe.naturalHeight || 0; };
      probe.src = data;
    }
  }
  function aiRun(g) {
    if (aiGen.busy) return;
    var text = ((DOC.getElementById('paAiText') || {}).value || '').trim();
    if (!text) { aiStatus('만들 그림을 먼저 적어 주세요 (예: 운동복 입은 미소녀)', 'bad'); return; }
    var sl = imgSlot(g.id, panelSlot) || {};
    var prompt = aiPromptOf(text, sl.name);
    var engine = aiEngineOf();
    aiBusy(true);
    aiShow('');
    var box = DOC.getElementById('paAiPrevBox');
    if (box) box.hidden = true;
    aiStatus('생성 중… (' + (engine === 'horde' ? 'AI Horde' : 'Pollinations') + ') — 보통 10~50초 걸립니다');
    var run;
    if (engine === 'horde') {
      run = aiHorde(prompt);
    } else if (engine === 'pollinations') {
      run = aiPollinations(prompt);
    } else {
      run = aiPollinations(prompt).catch(function (e) {
        aiStatus('Pollinations가 붙잡혔습니다(' + (e && e.status ? e.status : '오류') + ') — AI Horde로 넘어갑니다');
        return aiHorde(prompt);
      });
    }
    run.then(function (data) {
      aiBusy(false);
      aiShow(data);
      aiStatus('생성 완료 — [이 슬롯에 적용]을 누르면 지금 고른 적용 대상·등급으로 저장됩니다', 'good');
    }).catch(function (e) {
      aiBusy(false);
      aiStatus('생성 실패: ' + (e && e.message ? e.message : '알 수 없는 오류') + ' — 잠시 뒤 다시 시도해 주세요', 'bad');
    });
  }
  function aiApply(g) {
    if (!aiGen.data) { aiStatus('먼저 그림을 생성해 주세요', 'bad'); return; }
    var where = (DOC.querySelector('#paImgWhere input:checked') || {}).value || 'device';
    var grade = (DOC.querySelector('#paImgGrade input:checked') || {}).value || 'general';
    var w = aiGen.w || 512, h = aiGen.h || 768;
    aiStatus('적용 중…');
    applyImgSlot(g.id, panelSlot, { data: aiGen.data, w: w, h: h, name: 'AI 그림' }, where, grade).then(function (r) {
      var msg = (where === 'device' ? '나에게' : '모두에게') + ' AI 그림을 적용했습니다';
      if (r && r.tooBig) msg = '그림이 커서 모두에게 올릴 수 없습니다 — [나에게]로 적용해 주세요';
      renderPanel();
      var m = DOC.getElementById('paImgMsg');
      if (m) { m.className = 'paMsg ' + (r && r.tooBig ? 'bad' : 'good'); m.textContent = msg; }
      var m2 = DOC.getElementById('paAiMsg');
      if (m2) { m2.className = 'paMsg good'; m2.textContent = msg; }
    }).catch(function () { aiStatus('적용하지 못했습니다', 'bad'); });
  }
  function aiGenHtml(g, slot) {
    return '<div class="paLbl">✨ 무료 AI로 그림 생성</div>'
      + '<div class="paRow"><input class="paInpX" id="paAiText" maxlength="160" autocomplete="off" '
      + 'placeholder="예: 운동복 입은 미소녀 / 석양 해변 배경"></div>'
      + '<div class="paRow"><select class="paSel" id="paAiEngine">'
      + '<option value="auto">자동 (Pollinations → AI Horde)</option>'
      + '<option value="pollinations">Pollinations (빠름 · 45초 쿨타임)</option>'
      + '<option value="horde">AI Horde (무제한 · 약 40~50초)</option>'
      + '</select></div>'
      + '<div class="paRow"><button class="paGo" id="paAiGo" type="button">✨ 생성하기</button></div>'
      + '<div class="paMsg" id="paAiMsg">피클 크레딧을 쓰지 않는 무료 생성입니다. 한글 키워드(운동복·한복·비키니·해변·밤·숲…)는 영어 프롬프트로 자동 보강합니다.</div>'
      + '<div id="paAiPrevBox"' + (aiGen.data ? '' : ' hidden') + '>'
      + '<img id="paAiPrev" alt=""' + (aiGen.data ? ' src="' + aiGen.data + '"' : '') + ' style="width:100%;border-radius:12px;margin-top:6px">'
      + '<div class="paRow"><button class="paGo" id="paAiApply" type="button">이 슬롯에 적용</button></div>'
      + '</div>';
  }
  function wireAiGen(g) {
    var sel = DOC.getElementById('paAiEngine');
    if (sel) {
      sel.value = aiGen.engine;
      sel.addEventListener('change', function () { aiGen.engine = sel.value; });
    }
    var go = DOC.getElementById('paAiGo');
    if (go) {
      if (aiGen.busy) { go.disabled = true; go.textContent = '⏳ 생성 중…'; }
      go.addEventListener('click', function () { aiRun(g); });
    }
    var ap = DOC.getElementById('paAiApply');
    if (ap) ap.addEventListener('click', function () { aiApply(g); });
  }
  function wireImgPanel(g) {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    var sel = DOC.getElementById('paSlotSel');
    if (sel) sel.addEventListener('change', function () {
      panelSlot = sel.value; imgPending = null;
      var sheet = w.querySelector('.paSheet'), top = sheet ? sheet.scrollTop : 0;
      renderPanel();
      var s2 = DOC.querySelector('#paPanel .paSheet');
      if (s2) s2.scrollTop = top;
    });
    var file = DOC.getElementById('paImgFile');
    if (file) file.addEventListener('change', function () {
      var f = file.files && file.files[0];
      file.value = '';
      if (!f) return;
      var m = DOC.getElementById('paImgMsg');
      if (m) { m.className = 'paMsg'; m.textContent = '그림 준비 중…'; }
      compress(f).then(function (out) {
        imgPending = { data: out.data, w: out.w, h: out.h, name: (f.name || '그림').slice(0, 30) };
        var b = DOC.getElementById('paImgApply');
        if (b) b.disabled = false;
        var m2 = DOC.getElementById('paImgMsg');
        if (m2) { m2.className = 'paMsg'; m2.textContent = '고른 그림: ' + imgPending.name + ' (' + out.w + '×' + out.h + ') — 적용 대상을 고르고 [적용]을 누르세요'; }
      }).catch(function () {
        var m3 = DOC.getElementById('paImgMsg');
        if (m3) { m3.className = 'paMsg bad'; m3.textContent = '이 그림은 브라우저가 열지 못했어요 (HEIC 등) — JPG로 바꿔 주세요'; }
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('#paImgWhere label, #paImgGrade label'), function (lb) {
      lb.addEventListener('click', function () {
        var box = lb.parentNode;
        Array.prototype.forEach.call(box.querySelectorAll('label'), function (x) { x.classList.remove('on'); });
        lb.classList.add('on');
      });
    });
    var ap = DOC.getElementById('paImgApply');
    if (ap) ap.addEventListener('click', function () {
      var m = DOC.getElementById('paImgMsg');
      if (!imgPending) { if (m) { m.className = 'paMsg bad'; m.textContent = '먼저 그림을 골라 주세요'; } return; }
      var where = (w.querySelector('input[name=paImgWhere]:checked') || {}).value || 'device';
      var grade = (w.querySelector('input[name=paImgGrade]:checked') || {}).value || 'general';
      var img = imgPending;
      imgPending = null;
      var slot = panelSlot;
      if (m) { m.className = 'paMsg'; m.textContent = '저장 중…'; }
      applyImgSlot(g.id, slot, img, where, grade).then(function (r) {
        renderPanel();
        var m2 = document.getElementById('paImgMsg');
        if (m2) {
          if (r.tooBig) { m2.className = 'paMsg bad'; m2.textContent = '그림이 너무 커서 모두에게 올릴 수 없습니다 — 더 작은 사진을 고르거나 [나에게]로 적용해 주세요'; }
          else if (where === 'shared' && !r.sent) { m2.className = 'paMsg bad'; m2.textContent = '공용 저장소에 연결하지 못했습니다 — 잠시 뒤 다시 시도해 주세요'; }
          else { m2.className = 'paMsg good'; m2.textContent = (where === 'device' ? '나에게' : '모두에게') + ' 적용했습니다'; }
        }
        var s2 = document.querySelector('#paPanel .paSheet');
        if (s2) s2.scrollTop = s2.scrollHeight;
      });
    });
    var cl = DOC.getElementById('paImgClear');
    if (cl) cl.addEventListener('click', function () {
      clearImgSlot(g.id, panelSlot);
      renderPanel();
      var m = document.getElementById('paImgMsg');
      if (m) { m.className = 'paMsg good'; m.textContent = '기본 그림으로 되돌렸습니다'; }
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-delimg]'), function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        delImgItem(g.id, panelSlot, b.getAttribute('data-pa-delimgsrc'), b.getAttribute('data-pa-delimg'));
        renderPanel();
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-img]'), function (b) {
      b.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-pa-delimg')) return;
        var src = b.getAttribute('data-pa-imgsrc'), id = b.getAttribute('data-pa-img');
        var key = imgKeyOf(g.id, panelSlot);
        var rec = src === 'device' ? imgDev[key] : imgShared[key];
        if (!rec) return;
        rec.activeId = id;
        if (src === 'device') saveImgDevice(key); else publishImg(g.id, panelSlot);
        applyGameImg(g.id);
        renderPanel();
        var m = document.getElementById('paImgMsg');
        if (m) { m.className = 'paMsg good'; m.textContent = (src === 'device' ? '나에게' : '모두에게') + ' 이 그림으로 적용했습니다'; }
      });
    });
    wireAiGen(g);
  }
  function nickPanelHtml() {
    var list = permList();
    var rows = list.map(function (p) {
      var owner = normNickKey(p.nick) === normNickKey(ADMIN_NICK);
      return '<div class="paPerm" data-permnick-row="' + esc(p.key) + '">'
        + '<div class="paPermTop"><b>' + esc(p.nick) + '</b>'
        + (owner ? '<span class="paOwner">관리자 · 항상 모든 권한</span>' : '')
        + (owner ? '' : '<button class="paPermDel" type="button" data-permdel="' + esc(p.key) + '" aria-label="권한 삭제">✕</button>')
        + '</div>'
        + '<div class="paPermToggles">'
        + '<label class="' + (p.adult ? 'on' : '') + '"><input type="checkbox" data-permkey="' + esc(p.key) + '" data-permfield="adult"' + (p.adult ? ' checked' : '') + (owner ? ' disabled' : '') + '> 🌙 성인입장</label>'
        + '<label class="' + (p.img ? 'on' : '') + '"><input type="checkbox" data-permkey="' + esc(p.key) + '" data-permfield="img"' + (p.img ? ' checked' : '') + (owner ? ' disabled' : '') + '> 🖼️ 이미지변경</label>'
        + '<label class="' + (p.block ? 'on' : '') + '"><input type="checkbox" data-permkey="' + esc(p.key) + '" data-permfield="block"' + (p.block ? ' checked' : '') + (owner ? ' disabled' : '') + '> 🚫 접속차단</label>'
        + '</div></div>';
    }).join('');
    if (!rows) rows = '<div class="paEmpty">아직 명부에 등록된 닉네임이 없습니다.</div>';
    return '<div class="paLbl">닉네임별 권한 — 켜면 그 닉네임으로 접속한 사람에게 바로 적용됩니다</div>'
      + '<div class="paNickAdd"><input class="paInpX" id="paNickNew" maxlength="10" placeholder="닉네임 직접 입력" autocomplete="off"><button class="paGo" id="paNickAdd" type="button">추가</button></div>'
      + '<div class="paPermList">' + rows + '</div>'
      + '<div class="paNote">🌙 성인입장 — 성인용 게임 카드·성인용 배경/그림이 보입니다.<br>🖼️ 이미지변경 — 이 기기의 배경·게임 그림을 바꾸는 화면이 열립니다(공용 반영은 관리자만).<br>🚫 접속차단 — 그 닉네임으로는 포털·게임을 쓸 수 없습니다. <b>석호</b>는 언제나 모든 권한을 가집니다.</div>';
  }
  /* ── 📊 접속 모니터 탭 — portal_monitor.js 대시보드를 패널 안에 붙인다 ── */
  function wireMonPanel() {
    var host = DOC.getElementById('paMonHost');
    if (!host || !isAdmin()) return;
    if (!root.PortalMonitor || !root.PortalMonitor.dashboard) {
      host.innerHTML = '<div class="paNote">접속 모니터 모듈(portal_monitor.js)을 불러오지 못했습니다.</div>';
      return;
    }
    var ok = root.PortalMonitor.dashboard.mount(host, { compact: true, fullHref: './monitor/index.html' });
    if (!ok) host.innerHTML = '<div class="paNote">접속 모니터는 관리자만 열 수 있습니다.</div>';
  }
  function wireNickPanel() {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    Array.prototype.forEach.call(w.querySelectorAll('[data-permkey]'), function (cb) {
      cb.addEventListener('change', function () {
        var key = cb.getAttribute('data-permkey'), field = cb.getAttribute('data-permfield');
        var e = perm.map[key];
        var nick = (e && e.nick) || key;
        setPerm(nick, field, cb.checked);
        var lb = cb.parentNode;
        if (lb && lb.classList) lb.classList.toggle('on', cb.checked);
        var m = DOC.getElementById('paPermMsg');
        if (m) { m.className = 'paMsg good'; m.textContent = nick + ' — ' + (field === 'adult' ? '성인입장' : field === 'img' ? '이미지변경' : '접속차단') + (cb.checked ? ' 켬' : ' 끔'); }
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-permdel]'), function (b) {
      b.addEventListener('click', function () {
        var key = b.getAttribute('data-permdel');
        var e = perm.map[key];
        delPerm((e && e.nick) || key);
        renderPanel();
      });
    });
    var add = DOC.getElementById('paNickAdd'), inp = DOC.getElementById('paNickNew');
    function addNick() {
      var v = inp ? String(inp.value || '').replace(/\s+/g, ' ').trim().slice(0, 10) : '';
      if (!v) return;
      var e = perm.map[normNickKey(v)] || { nick: v, at: 0 };
      e.nick = v; e.at = Date.now();
      perm.map[normNickKey(v)] = e;
      publishPerm();
      renderPanel();
      var m = DOC.getElementById('paPermMsg');
      if (m) { m.className = 'paMsg good'; m.textContent = v + ' 님을 권한 명단에 올렸습니다 — 원하는 권한을 켜 주세요'; }
    }
    if (add) add.addEventListener('click', addNick);
    if (inp) inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); addNick(); } });
  }
  function listForDev(gameId) { return listFor(gameId, 'device'); }
  function say(msg, cls) {
    var m = DOC.getElementById('paMsg');
    if (!m) return;
    m.className = 'paMsg' + (cls ? ' ' + cls : '');
    m.textContent = msg;
  }
  function applyBg(gameId, img, where, grade) {
    if (!isAdmin() && canEditImages()) { where = 'device'; grade = 'general'; }
    if (where === 'shared') {
      return fitShared(img.data).then(function (fitted) {
        if (!fitted) { say('그림이 너무 커서 모두에게 올릴 수 없습니다 — 더 작은 사진을 골라 주세요', 'bad'); return null; }
        return applyBgNow(gameId, { data: fitted, w: img.w, h: img.h, name: img.name }, where, grade);
      });
    }
    return applyBgNow(gameId, img, where, grade);
  }
  function applyBgNow(gameId, img, where, grade) {
    var item = { id: nowId(), grade: grade, data: img.data, w: img.w, h: img.h, ts: Date.now(), name: img.name || '사진' };
    if (where === 'device') {
      var rec = dev[gameId] || { game: gameId, activeId: '', list: [] };
      rec.list = (rec.list || []).slice(-(MAX_LIST - 1)).concat([item]);
      rec.activeId = item.id;
      dev[gameId] = rec;
      saveDevice(gameId).then(function () { paintAll(gameId); renderPanel(); say('나에게 적용했습니다 — 이 기기에서만 보입니다', 'good'); });
    } else {
      var s = shared.games[gameId] || { at: 0, activeId: '', list: [] };
      s.list = (s.list || []).slice(-(MAX_LIST - 1)).concat([item]);
      s.activeId = item.id;
      shared.games[gameId] = s;
      /* 모두에게 = 이 기기의 개인 배경보다 우선 — 예전 “나에게” 적용은 꺼 둔다 */
      if (dev[gameId] && dev[gameId].activeId) {
        dev[gameId].activeId = '';
        saveDevice(gameId);
      }
      var n = publishBg(gameId);
      paintAll(gameId);
      renderPanel();
      say(n ? '모두에게 적용했습니다 — 공용 저장소에 올렸습니다' : '공용 저장소에 연결하지 못했습니다 — 잠시 뒤 다시 시도해 주세요', n ? 'good' : 'bad');
    }
  }
  function delBg(gameId, where, id) {
    if (where === 'device') {
      var rec = dev[gameId] || { activeId: '', list: [] };
      rec.list = (rec.list || []).filter(function (x) { return x.id !== id; });
      if (rec.activeId === id) rec.activeId = rec.list.length ? rec.list[rec.list.length - 1].id : '';
      dev[gameId] = rec;
      saveDevice(gameId).then(function () { paintAll(gameId); renderPanel(); say('삭제했습니다'); });
    } else {
      var s = shared.games[gameId] || { at: 0, activeId: '', list: [] };
      s.list = (s.list || []).filter(function (x) { return x.id !== id; });
      if (s.activeId === id) s.activeId = s.list.length ? s.list[s.list.length - 1].id : '';
      shared.games[gameId] = s;
      publishBg(gameId);
      paintAll(gameId); renderPanel(); say('삭제했습니다');
    }
  }

  /* ── 셋 적용 ─────────────────────────────────────────────── */
  function saveSetDev() {
    try { root.localStorage.setItem(SET_DEV_KEY, JSON.stringify(setDev)); } catch (e) {}
  }
  function loadSetDev() {
    try {
      var r = JSON.parse(root.localStorage.getItem(SET_DEV_KEY) || 'null');
      if (r && r.map) setDev = { map: r.map };
    } catch (e) {}
  }
  function gamesWithSet(grade) {
    var out = [];
    GAMES.forEach(function (g) {
      if (grade === 'general' || (SETS[g.id] && SETS[g.id].adult)) out.push(g.id);
    });
    return out;
  }
  function applyImageSet(grade, gameIds, where) {
    var t = Date.now();
    if (where === 'shared') {
      cfg.sets = cfg.sets || {};
      var devChanged = false;
      gameIds.forEach(function (gid) {
        var cur = cfg.sets[gid] || {};
        /* 일반용 = 기본 그림으로 되돌리기(성인용 셋도 같이 걷어 낸다) */
        if (grade === 'general') cfg.sets[gid] = { general: '', adult: '', at: t };
        else cfg.sets[gid] = { general: cur.general || '', adult: grade, at: t };
        /* 모두에게 적용하면 이 기기의 따로 고른 셋은 걷어 내고 공용 설정을 따른다 */
        if (setDev.map[gid]) { delete setDev.map[gid]; devChanged = true; }
      });
      if (devChanged) saveSetDev();
      var n = publishCfg();
      paintAll(); applyAllImgHooks();
      if (PAGE_GAME) applyToGamePage();
      return n;
    }
    gameIds.forEach(function (gid) {
      var cur = setDev.map[gid] || {};
      if (grade === 'general') setDev.map[gid] = { general: '', adult: '', at: t, own: 1 };
      else setDev.map[gid] = { general: cur.general || '', adult: grade, at: t, own: 1 };
    });
    saveSetDev();
    paintAll(); applyAllImgHooks();
    if (PAGE_GAME) applyToGamePage();
    return 1;
  }
  function setSampleUrls(gameId, id, n) {
    var d = setDef(gameId, id);
    if (!d || !d.slots) return [];
    var keys = Object.keys(d.slots), order = [], out = [];
    if (d.cover && d.slots[d.cover]) order.push(d.cover);
    for (var i = 0; i < keys.length; i++) if (order.indexOf(keys[i]) < 0) order.push(keys[i]);
    for (var j = 0; j < order.length && out.length < n; j++) {
      var u = setUrl(d.slots[order[j]]);
      if (out.indexOf(u) < 0) out.push(u);
    }
    return out;
  }

  /* ── 포털 부착 ──────────────────────────────────────────── */
  function wirePortal() {
    css();
    var btn = DOC.getElementById('gzAdminBtn');
    if (btn) btn.addEventListener('click', function () {
      if (isAdmin() || canEditImages()) openPanel(); else openLogin();
    });
    var bar = DOC.getElementById('gzFilter');
    if (bar) {
      Array.prototype.forEach.call(bar.querySelectorAll('[data-pa-filter]'), function (b) {
        b.addEventListener('click', function () {
          filterMode = b.getAttribute('data-pa-filter');
          applyFilter();
        });
      });
    }
    paintPortal();
  }

  /* ── 시작 ───────────────────────────────────────────────── */
  /* 닉네임이 바뀌면(로그아웃·닉네임 변경) 권한을 다시 판단한다.
     예전에는 1.5초마다 localStorage 를 읽었다(모든 게임 페이지에서 계속).
     2026-12-11 최적화: 닉네임이 실제로 바뀌는 순간(포털 접속 모듈의 gz-nick 이벤트·
     다른 탭의 storage 변경·탭 복귀)에만 확인하고, 안전망으로 5초/15초에 한 번만 돈다. */
  var lastNick = '';
  function nickTick() {
    try {
      var n = currentNick();
      if (n === lastNick) return;
      lastNick = n;
      paintAll();
      if (!isAdmin()) {
        var p = DOC.getElementById('paPanel');
        if (p && p.parentNode) p.parentNode.removeChild(p);
      }
    } catch (e) {}
  }
  try { root.addEventListener('gz-nick', nickTick); } catch (e) {}
  try {
    root.addEventListener('storage', function (e) {
      if (!e || !e.key || e.key === 'gamezone.profile.v1') nickTick();
    });
  } catch (e) {}
  document.addEventListener('visibilitychange', function () { if (!document.hidden) nickTick(); });
  setInterval(function () { if (!document.hidden) nickTick(); }, IS_PORTAL ? 5000 : 15000);
  lastNick = currentNick();
  try {
    var c = JSON.parse(root.localStorage.getItem('gamezone.admin.cfg.v2') || 'null');
    if (c && (c.adultGames || c.sets || c.undo)) cfg = { at: c.at || 0, adultGames: c.adultGames || {}, sets: c.sets || {}, undo: c.undo || {} };
  } catch (e) {}
  loadSetDev();
  try {
    var pm = JSON.parse(root.localStorage.getItem('gamezone.admin.perm.v1') || 'null');
    if (pm && pm.map) perm = { at: pm.at || 0, map: pm.map };
  } catch (e) {}
  loadDevice().then(function () {
    if (IS_PORTAL) paintPortal(); else applyToGamePage();
  });
  /* 이미지 슬롯 — 이 기기 저장분과 공용 캐시를 먼저 읽어 두면 화면이 깜빡이지 않는다 */
  loadImgDevice();
  loadImgCache();
  /* 공용 저장소 구독 — 포털·게임 모두 */
  (function waitBus(n) {
    if (bus()) { subscribe(); return; }
    if (n > 40) return;
    setTimeout(function () { waitBus(n + 1); }, 150);
  })(0);

  /* 게임 화면 안 적용 — 게임 스크립트가 DOMContentLoaded 에서 CustomBG.applyActive 를
     부르기 전에 감싸 두어야, 나중에 도착한 관리자 배경도 게임 화면에 걸린다. */
  if (PAGE_GAME && GAME[PAGE_GAME] && GAME[PAGE_GAME].bg === 'cbg') wrapCustomBG();

  if (DOC.readyState === 'loading') {
    DOC.addEventListener('DOMContentLoaded', function () {
      if (IS_PORTAL) wirePortal(); else setTimeout(applyToGamePage, 400);
    });
  } else {
    if (IS_PORTAL) wirePortal(); else setTimeout(applyToGamePage, 400);
  }

  root.PortalAdmin = {
    version: 2,
    games: GAMES,
    isAdmin: isAdmin,
    login: login,
    loginDetail: loginDetail,
    logout: logout,
    openLogin: openLogin,
    openPanel: openPanel,
    isAdultGame: isAdultGame,
    undoOf: undoOf,
    undoChoices: UNDO_CHOICES,
    undoDefault: UNDO_DEFAULT,
    adultGames: function () { return cfg.adultGames || {}; },
    findBg: findBg,
    bgUrlFor: bgUrlFor,
    /* ── 이미지 슬롯(배경 말고 다른 그림) ── */
    imgSlots: IMG_SLOTS,
    imgSlot: imgSlot,
    imgMap: imgMapFor,
    imgUrlFor: imgUrlFor,
    imgItems: imgItems,
    onImg: onImg,
    applyImgSlot: applyImgSlot,
    aiPrompt: function (text, slotName) { return aiPromptOf(text, slotName); },
    aiState: function () { return { engine: aiGen.engine, busy: aiGen.busy, has: !!aiGen.data, w: aiGen.w, h: aiGen.h }; },
    clearImgSlot: clearImgSlot,
    delImgItem: delImgItem,
    applyImages: applyGameImg,
    /* ── 이미지 셋(일반용·성인용) ── */
    sets: SETS,
    setLayer: setLayer,
    setForViewer: setForViewer,
    setSlotUrl: setSlotUrl,
    applyImageSet: applyImageSet,
    setSampleUrls: setSampleUrls,
    setDeviceState: function () { return setDev.map; },
    /* ── 닉네임 ‘석호’ 가입 창에서 쓰는 관리자 확인 ── */
    isProtectedNick: isProtectedNick,
    adminCheck: adminCheck,
    grantSession: grantSession,
    /* ── 닉네임별 권한 ── */
    perms: function () { return perm.map; },
    permOf: permOf,
    permList: permList,
    setPerm: setPerm,
    delPerm: delPerm,
    publishPerm: publishPerm,
    seeAdult: seeAdult,
    canEditImages: canEditImages,
    isBlocked: isBlocked,
    sharedRecord: function (id) { return shared.games[id] || null; },
    deviceRecord: function (id) { return dev[id] || null; },
    refresh: paintAll,
    sha256: sha256,
    adminHash: ADMIN_HASH,
    applyBgNow: function (gameId) { if (IS_PORTAL) paintPortal(); else applyToGamePage(); },
    pageGame: function () { return PAGE_GAME; }
  };
})(window);
