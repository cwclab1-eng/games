<script>
/* =========================================================
   임금님 전복 — 완도 노화도 산지직송 판매 페이지
   주문·설정 저장: localStorage (이 브라우저에만)
   ========================================================= */
(function () {
  'use strict';

  var LS_KEY = 'imgeumnim_abalone_v1';
  var SESSION_KEY = 'imgeumnim_abalone_session';
  var STATUSES = ['입금대기', '입금완료', '발송준비', '발송완료', '취소'];
  var COURIERS = ['우체국택배', 'CJ대한통운', '한진택배', '롯데택배', 'NH농협택배', '직접배송'];
  var PAY_LABEL = { bank: '무통장 입금', store: '스마트스토어', kakao: '카카오페이' };

  /* ---------------- 저장소 (localStorage 불가 시 메모리) ---------------- */
  var mem = {};
  var store = {
    get: function (k) {
      try { return localStorage.getItem(k); } catch (e) { return mem[k] == null ? null : mem[k]; }
    },
    set: function (k, v) {
      try { localStorage.setItem(k, v); return true; }
      catch (e) { mem[k] = v; return false; }
    },
    del: function (k) {
      try { localStorage.removeItem(k); } catch (e) { }
      delete mem[k];
    },
    sess: {
      get: function (k) { try { return sessionStorage.getItem(k); } catch (e) { return mem['s:' + k] || null; } },
      set: function (k, v) { try { sessionStorage.setItem(k, v); } catch (e) { mem['s:' + k] = v; } },
      del: function (k) { try { sessionStorage.removeItem(k); } catch (e) { } delete mem['s:' + k]; }
    }
  };

  /* ---------------- 기본값 ---------------- */
  function defaults() {
    return {
      version: 1,
      admin: { pw: '1234' },
      seller: {
        shopName: '임금님 전복',
        owner: '정○○',
        origin: '전남 완도군 노화읍',
        phone: '010-0000-0000',
        hours: '평일 09:00 ~ 18:00 (주말·공휴일은 문자 문의)',
        email: '',
        bizNo: '',
        mailOrderNo: ''
      },
      products: [
        {
          id: 'p67', name: '6~7미', sub: '특품 · 큼직한 전복', rank: '특품',
          desc: '1kg에 6~7마리, 한 마리 140~165g 내외. 회·버터구이·찜처럼 전복 모양을 살리고 싶은 요리에 잘 어울립니다.',
          menu: '회 · 구이 · 찜',
          price: 65000, sale: 58000, stock: true, img: ''
        },
        {
          id: 'p89', name: '8~9미', sub: '고급 · 가장 인기', rank: '인기',
          desc: '1kg에 8~9마리, 한 마리 110~125g 내외. 선물에도, 집에서도 부담 없는 가장 많이 나가는 사이즈입니다.',
          menu: '선물 · 구이 · 찜',
          price: 55000, sale: 49000, stock: true, img: ''
        },
        {
          id: 'p10', name: '10미 이상', sub: '실속 · 알찬 구성', rank: '실속',
          desc: '1kg에 10마리 이상. 잘게 썰어 넣는 전복죽·미역국에 알맞은 실속 구성입니다.',
          menu: '죽 · 미역국 · 볶음',
          price: 48000, sale: 43000, stock: true, img: ''
        }
      ],
      options: { giftFee: 3000, maxKg: 10 },
      payment: {
        bank: '농협',
        account: '000-0000-0000-00',
        holder: '정○○',
        guide: '입금자명을 주문하신 분 성함과 같게 입력해 주세요. 입금이 확인되면 순서대로 출고합니다.',
        cashReceipt: '현금영수증이 필요하시면 배송 메시지에 휴대폰 번호를 남겨 주세요. 발급해 드립니다.',
        storeUrl: '',
        kakaoUrl: '',
        shipFee: 0,
        freeOver: 0
      },
      returns: {
        address: '전남 완도군 노화읍 ○○리 (임금님 전복 출하장)',
        fee: 6000,
        policy: '생물 상품의 특성상 단순 변심에 의한 반품은 어렵습니다. 배송 중 파손이나 폐사가 있으면 수령 후 24시간 안에 사진과 함께 연락 주시면 교환 또는 환불해 드립니다.',
        rules: [
          '생물 특성상 단순 변심·주문 착오에 의한 반품·교환은 어렵습니다.',
          '배송 중 파손·폐사는 수령 즉시(24시간 이내) 사진을 보내 주시면 교환 또는 환불해 드립니다.',
          '수령 후 냉장 보관하지 않아 생긴 변질은 책임지지 않습니다.',
          '주소 오기·부재로 인한 반송은 왕복 배송비가 발생할 수 있습니다.'
        ]
      },
      orders: [],
      photos: {},
      seq: 0
    };
  }

  function deepClone(o) { return JSON.parse(JSON.stringify(o)); }

  function loadState() {
    var raw = store.get(LS_KEY);
    if (!raw) return defaults();
    var s;
    try { s = JSON.parse(raw); } catch (e) { return defaults(); }
    return mergeState(s);
  }

  function mergeState(s) {
    var d = defaults();
    if (!s || typeof s !== 'object') return d;
    // 얕은 병합 + 민감한 부분은 기본값 유지
    d.admin = Object.assign(d.admin, s.admin || {});
    d.seller = Object.assign(d.seller, s.seller || {});
    d.options = Object.assign(d.options, s.options || {});
    d.payment = Object.assign(d.payment, s.payment || {});
    d.returns = Object.assign(d.returns, s.returns || {});
    if (Array.isArray(s.returns && s.returns.rules)) d.returns.rules = s.returns.rules;
    d.photos = Object.assign(d.photos, s.photos || {});
    if (Array.isArray(s.products)) {
      d.products = d.products.map(function (base) {
        var found = null;
        for (var i = 0; i < s.products.length; i++) if (s.products[i] && s.products[i].id === base.id) found = s.products[i];
        return found ? Object.assign({}, base, found) : base;
      });
      // 관리자가 추가한 규격이 있으면 뒤에 붙인다
      s.products.forEach(function (p) {
        if (p && p.id && !d.products.some(function (x) { return x.id === p.id; })) d.products.push(p);
      });
    }
    if (Array.isArray(s.orders)) d.orders = s.orders;
    if (typeof s.seq === 'number') d.seq = s.seq;
    return d;
  }

  var state = loadState();

  function saveState() {
    var ok = store.set(LS_KEY, JSON.stringify(state));
    if (!ok) toast('저장 공간이 부족합니다. 사진을 줄이거나 백업 후 정리해 주세요.');
    return ok;
  }

  /* ---------------- 유틸 ---------------- */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function won(n) { return Number(n || 0).toLocaleString('ko-KR') + '원'; }
  function onlyDigits(s) { return String(s || '').replace(/[^0-9]/g, ''); }
  function todayStr(d) {
    var t = d || new Date();
    var m = String(t.getMonth() + 1); if (m.length < 2) m = '0' + m;
    var dd = String(t.getDate()); if (dd.length < 2) dd = '0' + dd;
    return t.getFullYear() + '-' + m + '-' + dd;
  }
  function fmtDateTime(iso) {
    if (!iso) return '-';
    var t = new Date(iso);
    if (isNaN(t.getTime())) return iso;
    return todayStr(t) + ' ' + String(t.getHours()).padStart(2, '0') + ':' + String(t.getMinutes()).padStart(2, '0');
  }
  function toast(msg) {
    var el = $('#toast');
    el.textContent = msg;
    el.classList.add('on');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.classList.remove('on'); }, 2200);
  }
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0;pointer-events:none';
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  function download(filename, content, mime) {
    var blob = new Blob([content], { type: mime || 'text/plain;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1200);
  }
  function activeProducts() { return state.products.filter(function (p) { return p.stock; }); }
  function priceOf(p) { return (p.sale && p.sale < p.price) ? p.sale : p.price; }

  /* ---------------- 사진 ---------------- */
  var PHOTO_DEFS = window.JW_PHOTOS || {};
  function photoSrc(key) {
    var def = PHOTO_DEFS[key];
    if (!def) return '';
    if (def.product) {
      var p = productById(def.product);
      if (p && p.img) return p.img;
    } else if (state.photos && state.photos[key]) {
      return state.photos[key];
    }
    return def.src || '';
  }
  function hasCustomPhoto(key) {
    var def = PHOTO_DEFS[key];
    if (!def) return false;
    if (def.product) {
      var p = productById(def.product);
      return !!(p && p.img);
    }
    return !!(state.photos && state.photos[key]);
  }
  function renderPhotos() {
    var hero = $('#heroPhoto');
    if (hero) hero.src = photoSrc('hero');
    var pack = $('#packPhoto');
    if (pack) pack.src = photoSrc('packing');
    $$('#recipeGrid .rcard').forEach(function (b) {
      var img = b.querySelector('.rthumb img');
      if (img) img.src = photoSrc(b.getAttribute('data-recipe'));
    });
  }

  /* ---------------- 요리 데이터 ---------------- */
  var RECIPES = {
    hoe: {
      title: '전복회', icon: 'i-knife',
      intro: '살아 있는 전복을 얇게 썰어 초고추장에 찍어 먹습니다. 쫄깃한 식감이 살아 있어야 하니 손질 후 바로 드세요.',
      ing: ['활전복 2~3마리', '초고추장', '참기름 약간', '깨소금', '깻잎·미나리'],
      steps: [
        '전복을 솔로 문질러 씻고, 숟가락으로 껍데기에서 살을 떼어 냅니다.',
        '내장과 쓸개를 분리합니다. 쓸개가 터지면 살이 써지니 조심하세요.',
        '살을 키친타월로 물기를 빼고 결 반대로 얇게 저며 줍니다.',
        '깻잎이나 미나리를 깔고 전복회를 올린 뒤 참기름과 깨소금을 살짝 뿌립니다.',
        '초고추장을 곁들여 바로 먹습니다. 남은 살은 버터구이로 돌려도 좋습니다.'
      ],
      tip: '회로 먹을 전복은 6~7미처럼 큰 사이즈가 썰기 좋습니다. 손질 전까지는 젖은 천을 덮어 냉장 보관하세요.'
    },
    butter: {
      title: '전복버터구이', icon: 'i-pan',
      intro: '버터와 간장만 있으면 실패 없이 근사한 한 접시가 됩니다. 아이들 반찬으로도 잘 먹어요.',
      ing: ['활전복 2마리', '버터 20g', '간장 1큰술', '맛술 1큰술', '다진 마늘 1/2작은술', '쪽파·깨'],
      steps: [
        '손질한 전복 살을 반으로 갈라 두툼하게 편으로 만듭니다.',
        '간장·맛술·다진 마늘을 섞어 양념장을 만듭니다.',
        '팬을 중불로 달군 뒤 버터를 녹이고 전복을 올립니다.',
        '한 면이 노릇해지면 뒤집어 양념장을 두릅니다. 버터가 타지 않게 불을 조절하세요.',
        '쪽파와 깨를 뿌려 마무리합니다. 껍데기에 담아 내면 그럴듯합니다.'
      ],
      tip: '전복 내장을 잘게 다져 양념장에 넣으면 감칠맛이 확 올라갑니다.'
    },
    porridge: {
      title: '전복죽', icon: 'i-bowl',
      intro: '내장까지 갈아 넣어 진한 초록빛이 도는 전복죽입니다. 속이 편한 한 끼로 좋습니다.',
      ing: ['활전복 2마리', '불린 쌀 1컵', '참기름 1큰술', '물 6컵', '소금 약간', '깨소금'],
      steps: [
        '불린 쌀을 참기름에 볶아 투명해지게 합니다.',
        '전복 살은 잘게 다지고, 내장은 물을 조금 넣어 곱게 갈아 둡니다.',
        '쌀에 물을 붓고 끓이다가 쌀알이 퍼지면 전복 살을 넣습니다.',
        '걸쭉해지면 갈아 둔 내장을 넣고 한소끔 더 끓입니다.',
        '소금으로 간을 맞추고 깨소금을 뿌려 냅니다.'
      ],
      tip: '내장을 넣으면 색이 진해지고 감칠맛이 좋아집니다. 내장이 부담스러우면 살만 넣어도 충분합니다.'
    },
    soup: {
      title: '전복미역국', icon: 'i-pot',
      intro: '생일 아침이나 몸이 허할 때 올리는 기본 국입니다. 미역과 전복의 조합은 언제나 옳습니다.',
      ing: ['활전복 2마리', '건미역 한 줌', '참기름 1큰술', '국간장 1큰술', '다진 마늘 1작은술', '물 6컵'],
      steps: [
        '건미역을 물에 불려 씻고 먹기 좋게 썹니다.',
        '냄비에 참기름을 두르고 미역을 볶다가 전복 살을 넣어 함께 볶습니다.',
        '물을 붓고 센 불에서 끓입니다.',
        '끓어오르면 국간장과 다진 마늘로 간을 하고 중불에서 15분 더 끓입니다.',
        '간을 보고 부족하면 소금으로 맞춘 뒤 그릇에 담아 냅니다.'
      ],
      tip: '미역을 참기름에 충분히 볶아야 국물이 진해집니다. 전복 껍데기를 함께 끓이면 국물 맛이 더 깊어집니다.'
    },
    steam: {
      title: '전복찜', icon: 'i-steam',
      intro: '껍데기째 쪄서 버터간장 소스에 찍어 먹습니다. 손님상에 올리기 좋은 메뉴입니다.',
      ing: ['활전복 3마리', '청주 2큰술', '버터 20g', '간장 1큰술', '다진 마늘·쪽파', '통후추 약간'],
      steps: [
        '전복을 솔로 깨끗이 씻어 껍데기째 준비합니다.',
        '찜기에 물과 청주, 통후추를 넣고 물이 끓으면 전복을 올립니다.',
        '뚜껑을 덮고 6~8분 쪄 줍니다. 크기가 크면 2분 정도 더 쪄 주세요.',
        '버터를 녹여 간장·다진 마늘·쪽파와 섞어 소스를 만듭니다.',
        '전복을 껍데기째 접시에 담고 소스를 곁들여 냅니다.'
      ],
      tip: '너무 오래 쪄면 살이 질겨집니다. 살이 하얗게 익고 탄력이 생기면 바로 꺼내세요.'
    }
  };

  /* =========================================================
     화면(판매 페이지) 렌더
     ========================================================= */
  function renderStorefront() {
    var s = state.seller, p = state.payment, r = state.returns;

    $('#brandName').textContent = s.shopName;
    $('#brandOrigin').textContent = s.origin + ' · 산지직송';
    $('#topPhone').textContent = s.phone;
    $('#topCall').setAttribute('href', s.phone ? 'tel:' + onlyDigits(s.phone) : '#');

    $('#footShop').textContent = s.shopName;
    $('#footShop2').textContent = s.shopName;
    $('#footOwner').textContent = s.owner || '—';
    $('#footOrigin').textContent = s.origin || '—';
    $('#footHours').textContent = s.hours || '—';
    var fp = $('#footPhone');
    fp.textContent = s.phone || '—';
    fp.setAttribute('href', s.phone ? 'tel:' + onlyDigits(s.phone) : '#');
    if (s.bizNo || s.mailOrderNo) {
      $('#footBizRow').hidden = false;
      $('#footBiz').textContent = [s.bizNo, s.mailOrderNo ? '통신판매업 ' + s.mailOrderNo : ''].filter(Boolean).join(' / ');
    } else {
      $('#footBizRow').hidden = true;
    }
    $('#footBank').textContent = p.bank;
    $('#footAccount').textContent = p.account;
    $('#footHolder').textContent = p.holder;
    $('#footYear').textContent = String(new Date().getFullYear());

    $('#returnPolicyText').textContent = r.policy;
    $('#returnAddr').textContent = r.address;
    $('#returnFee').textContent = Number(r.fee) > 0 ? won(r.fee) : '무료';
    $('#returnRules').innerHTML = (r.rules || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');

    var fee = Number(p.shipFee) || 0;
    var freeOver = Number(p.freeOver) || 0;
    $('#shipFeeNote').textContent = fee === 0
      ? '무료 배송 (제주·도서산간은 추가 배송비가 있을 수 있습니다)'
      : (freeOver > 0 ? won(freeOver) + ' 이상 무료 배송 · 기본 ' + won(fee) : '기본 배송비 ' + won(fee));

    $('#giftFeeLabel').textContent = Number(state.options.giftFee) > 0 ? '+' + won(state.options.giftFee) : '무료';

    renderProducts();
    renderPhotos();

    var prices = activeProducts().map(priceOf);
    var from = prices.length ? Math.min.apply(null, prices) : 0;
    $('#heroFromPrice').textContent = from ? won(from) : '품절';
    $('#mcPrice').textContent = from ? '1kg ' + won(from) + '부터' : '오늘 준비된 수량이 없습니다';
    $('#mcOrder').disabled = !activeProducts().length;
    $('#mcOrder').textContent = activeProducts().length ? '주문하기' : '품절';
  }

  function renderProducts() {
    var grid = $('#productGrid');
    var html = state.products.map(function (p, idx) {
      var now = priceOf(p);
      var hasSale = p.sale && p.sale < p.price;
      var off = hasSale ? Math.round((1 - p.sale / p.price) * 100) : 0;
      var featured = p.id === 'p89' || idx === 1;
      var src = photoSrc(p.id);
      var media = src
        ? '<img src="' + esc(src) + '" alt="' + esc(p.name) + ' 활전복 사진" loading="eager" decoding="async">'
        : '<svg class="shell-mini" viewBox="0 0 240 220" aria-hidden="true"><use href="#i-shell"/></svg><span class="veil"></span>';
      return '' +
        '<article class="pcard' + (featured ? ' featured' : '') + '" data-product="' + esc(p.id) + '">' +
          '<div class="pcard-media">' + media +
            (p.rank ? '<span class="rank">' + esc(p.rank) + '</span>' : '') +
            '<span class="kg">1kg 기준</span>' +
            (!p.stock ? '<span class="soldout">품절</span>' : '') +
          '</div>' +
          '<div class="pcard-body">' +
            '<div class="pcard-top"><span class="pcard-name">' + esc(p.name) + '</span><span class="pcard-sub">' + esc(p.sub || '') + '</span></div>' +
            '<p class="pcard-desc">' + esc(p.desc || '') + '</p>' +
            '<div class="pcard-tags"><span>' + esc(p.menu || '전복') + '</span><span>산소 싱싱팩</span></div>' +
            '<div class="pcard-price">' +
              '<span class="now">' + won(now) + '<small>/1kg</small></span>' +
              (hasSale ? '<span class="was">' + won(p.price) + '</span><span class="off">' + off + '%</span>' : '') +
            '</div>' +
            '<button class="btn ' + (featured ? 'gold' : '') + ' block" type="button" data-order="' + esc(p.id) + '"' + (p.stock ? '' : ' disabled') + '>' +
              (p.stock ? '이 규격 주문하기' : '품절 — 재입고 준비 중') +
            '</button>' +
          '</div>' +
        '</article>';
    }).join('');
    grid.innerHTML = html;
  }

  /* =========================================================
     모달 공통
     ========================================================= */
  var openMasks = [];
  function openMask(id) {
    var m = document.getElementById(id);
    if (!m) return;
    m.classList.add('open');
    if (openMasks.indexOf(id) < 0) openMasks.push(id);
    document.body.classList.add('locked');
    var f = m.querySelector('input:not([type=radio]):not([type=checkbox]), select, textarea, button');
    if (f) setTimeout(function () { try { f.focus({ preventScroll: true }); } catch (e) { } }, 120);
  }
  function closeMask(id) {
    var m = document.getElementById(id);
    if (!m) return;
    m.classList.remove('open');
    openMasks = openMasks.filter(function (x) { return x !== id; });
    if (!openMasks.length) document.body.classList.remove('locked');
  }
  function closeAllMasks() { openMasks.slice().forEach(closeMask); }

  document.addEventListener('click', function (e) {
    var closer = e.target.closest('[data-close]');
    if (closer) {
      var id = closer.getAttribute('data-close');
      if (id) closeMask(id);
      return;
    }
    if (e.target.classList && e.target.classList.contains('mask')) {
      if (e.target.id !== 'adminMask' || true) closeMask(e.target.id);
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      if (openMasks.length) closeMask(openMasks[openMasks.length - 1]);
      else if ($('#adminPanel').classList.contains('open')) closeAdmin();
    }
  });

  /* =========================================================
     주문서
     ========================================================= */
  var draft = { productId: null, qty: 1, gift: false, brush: true, pay: 'bank' };

  function maxKg() { return Math.max(1, Number(state.options.maxKg) || 10); }
  function giftFee() { return Number(state.options.giftFee) || 0; }
  function shipFeeFor(subtotal) {
    var fee = Number(state.payment.shipFee) || 0;
    var freeOver = Number(state.payment.freeOver) || 0;
    if (fee <= 0) return 0;
    if (freeOver > 0 && subtotal >= freeOver) return 0;
    return fee;
  }
  function productById(id) {
    for (var i = 0; i < state.products.length; i++) if (state.products[i].id === id) return state.products[i];
    return null;
  }

  function openOrder(productId) {
    var p = productById(productId) || activeProducts()[0];
    if (!p || !p.stock) { toast('지금은 주문할 수 없는 규격입니다.'); return; }
    draft = { productId: p.id, qty: 1, gift: false, brush: true, pay: 'bank' };
    $('#optGift').checked = false;
    $('#optBrush').checked = true;
    $('#qtyValue').textContent = '1kg';
    $('#orderErr').classList.remove('on');
    $('#orderErr').textContent = '';
    ['errRecvName', 'errRecvPhone', 'errRecvAddr'].forEach(function (id) {
      var el = document.getElementById(id); if (el) el.textContent = '';
    });
    ['recvName', 'recvPhone', 'recvAddr'].forEach(function (id) { document.getElementById(id).classList.remove('bad'); });

    // 배송 희망일: 내일부터
    var t = new Date(); t.setDate(t.getDate() + 1);
    var min = todayStr(t);
    $('#wantDate').setAttribute('min', min);
    if ($('#wantDate').value && $('#wantDate').value < min) $('#wantDate').value = '';

    renderSpecList();
    renderBankBox();
    renderPayOptions();
    updateSummary();
    openMask('orderMask');
    setTimeout(function () {
      var first = $('#recvName');
      if (first && !first.value) first.focus({ preventScroll: true });
    }, 200);
  }

  function renderSpecList() {
    var list = $('#specList');
    list.innerHTML = state.products.map(function (p) {
      var on = p.id === draft.productId;
      var now = priceOf(p);
      var hasSale = p.sale && p.sale < p.price;
      return '' +
        '<label class="spec' + (on ? ' on' : '') + '" data-spec="' + esc(p.id) + '">' +
          '<input type="radio" name="spec" value="' + esc(p.id) + '"' + (on ? ' checked' : '') + (p.stock ? '' : ' disabled') + '>' +
          '<div><span class="sname">' + esc(p.name) + (p.stock ? '' : ' · 품절') + '</span><span class="sdesc">' + esc(p.sub || '') + ' · 1kg</span></div>' +
          '<span class="sprice">' + won(now) + (hasSale ? '<small>' + won(p.price) + '</small>' : '') + '</span>' +
        '</label>';
    }).join('');
  }

  $('#specList').addEventListener('change', function (e) {
    var r = e.target.closest('input[name=spec]');
    if (!r) return;
    draft.productId = r.value;
    draft.qty = 1;
    $('#qtyValue').textContent = '1kg';
    $$('.spec', $('#specList')).forEach(function (el) { el.classList.toggle('on', el.getAttribute('data-spec') === draft.productId); });
    updateSummary();
  });

  $('#qtyMinus').addEventListener('click', function () {
    if (draft.qty > 1) { draft.qty--; $('#qtyValue').textContent = draft.qty + 'kg'; updateSummary(); }
  });
  $('#qtyPlus').addEventListener('click', function () {
    if (draft.qty < maxKg()) { draft.qty++; $('#qtyValue').textContent = draft.qty + 'kg'; updateSummary(); }
    else toast('1회 주문은 최대 ' + maxKg() + 'kg까지입니다.');
  });
  $('#optGift').addEventListener('change', function () { draft.gift = this.checked; updateSummary(); });
  $('#optBrush').addEventListener('change', function () { draft.brush = this.checked; updateSummary(); });

  function renderPayOptions() {
    // 링크가 없는 결제 수단은 숨김
    $$('#payList .spec').forEach(function (el) {
      var kind = el.getAttribute('data-pay');
      if (kind === 'bank') { el.hidden = false; return; }
      var url = kind === 'store' ? state.payment.storeUrl : state.payment.kakaoUrl;
      el.hidden = !url;
      if (!url && el.querySelector('input').checked) {
        el.querySelector('input').checked = false;
        $('#payList .spec[data-pay=bank] input').checked = true;
        draft.pay = 'bank';
      }
    });
    $$('#payList .spec').forEach(function (el) {
      el.classList.toggle('on', el.querySelector('input').checked);
    });
    $('#orderPayExtra').textContent = '';
  }

  $('#payList').addEventListener('change', function (e) {
    var r = e.target.closest('input[name=pay]');
    if (!r) return;
    draft.pay = r.value;
    $$('#payList .spec').forEach(function (el) { el.classList.toggle('on', el.querySelector('input').checked); });
    var extra = '';
    if (draft.pay === 'store') extra = '결제 후 주문서를 접수해 주세요. 스마트스토어 주문번호를 배송 메시지에 남겨 주시면 더 빠릅니다.';
    if (draft.pay === 'kakao') extra = '카카오페이로 송금하신 뒤 주문서를 접수해 주세요.';
    $('#orderPayExtra').textContent = extra;
    $('#orderBankBox').style.display = draft.pay === 'bank' ? '' : 'none';
  });

  function renderBankBox() {
    var p = state.payment;
    $('#orderBankAcct').textContent = p.bank + ' ' + p.account;
    $('#orderBankHolder').textContent = p.holder;
    $('#orderBankGuide').textContent = p.guide || '';
    $('#orderBankBox').style.display = draft.pay === 'bank' ? '' : 'none';
  }

  function computeTotals() {
    var p = productById(draft.productId);
    if (!p) return { unit: 0, subtotal: 0, gift: 0, ship: 0, total: 0, name: '' };
    var unit = priceOf(p);
    var subtotal = unit * draft.qty;
    var gift = draft.gift ? giftFee() : 0;
    var ship = shipFeeFor(subtotal);
    return { unit: unit, subtotal: subtotal, gift: gift, ship: ship, total: subtotal + gift + ship, name: p.name };
  }

  function updateSummary() {
    var t = computeTotals();
    $('#sumSpecName').textContent = t.name + ' · ' + draft.qty + 'kg';
    $('#sumProduct').textContent = won(t.subtotal);
    $('#sumGiftRow').hidden = !draft.gift;
    $('#sumGift').textContent = won(t.gift);
    $('#sumShip').textContent = t.ship > 0 ? won(t.ship) : '무료';
    $('#sumTotal').textContent = won(t.total);
  }

  $('#sameAsBuyer').addEventListener('change', function () {
    $('#buyerBlock').hidden = this.checked;
    if (this.checked) { $('#buyerName').value = ''; $('#buyerPhone').value = ''; }
  });

  function setErr(inputId, errId, msg) {
    var inp = document.getElementById(inputId);
    var er = document.getElementById(errId);
    if (inp) inp.classList.toggle('bad', !!msg);
    if (er) er.textContent = msg || '';
    return !msg;
  }

  $('#orderForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var errBox = $('#orderErr');
    var problems = [];
    errBox.classList.remove('on');

    var p = productById(draft.productId);
    if (!p || !p.stock) problems.push('주문할 규격을 선택해 주세요.');

    var recvName = $('#recvName').value.trim();
    var recvPhone = $('#recvPhone').value.trim();
    var recvAddr = $('#recvAddr').value.trim();
    var phoneOk = onlyDigits(recvPhone).length >= 9 && onlyDigits(recvPhone).length <= 11;

    if (!recvName) { setErr('recvName', 'errRecvName', '받는 분 성함을 적어 주세요.'); problems.push('받는 분 성함'); }
    else setErr('recvName', 'errRecvName', '');
    if (!phoneOk) { setErr('recvPhone', 'errRecvPhone', '연락처를 정확히 적어 주세요. (예: 010-1234-5678)'); problems.push('받는 분 연락처'); }
    else setErr('recvPhone', 'errRecvPhone', '');
    if (recvAddr.length < 5) { setErr('recvAddr', 'errRecvAddr', '주소를 적어 주세요.'); problems.push('주소'); }
    else setErr('recvAddr', 'errRecvAddr', '');

    var same = $('#sameAsBuyer').checked;
    var buyerName = same ? recvName : $('#buyerName').value.trim();
    var buyerPhone = same ? recvPhone : $('#buyerPhone').value.trim();
    if (!same) {
      if (!buyerName) problems.push('주문하시는 분 성함');
      if (onlyDigits(buyerPhone).length < 9) problems.push('주문하시는 분 연락처');
    }
    var wantDate = $('#wantDate').value;
    if (wantDate && wantDate < todayStr()) problems.push('배송 희망일(오늘 이후로 선택)');
    if (!$('#agree').checked) problems.push('개인정보 수집·이용 동의');

    if (problems.length) {
      errBox.textContent = '확인해 주세요: ' + problems.join(' · ');
      errBox.classList.add('on');
      if (problems.indexOf('개인정보 수집·이용 동의') >= 0) $('#agree').focus();
      return;
    }

    var t = computeTotals();
    state.seq = (Number(state.seq) || 0) + 1;
    var no = 'JW' + todayStr().slice(2).replace(/-/g, '') + '-' + String(state.seq).padStart(4, '0');
    var now = new Date();
    var order = {
      no: no,
      at: now.toISOString(),
      buyerName: buyerName,
      buyerPhone: buyerPhone,
      recvName: recvName,
      recvPhone: recvPhone,
      recvAddr: recvAddr,
      recvAddr2: $('#recvAddr2').value.trim(),
      recvMemo: $('#recvMemo').value.trim(),
      productId: p.id,
      spec: p.name,
      kg: draft.qty,
      unitPrice: t.unit,
      productTotal: t.subtotal,
      gift: draft.gift,
      giftFee: t.gift,
      brush: draft.brush,
      shipFee: t.ship,
      total: t.total,
      wantDate: wantDate,
      pay: draft.pay,
      status: '입금대기',
      courier: '우체국택배',
      tracking: '',
      memo: ''
    };
    state.orders.unshift(order);
    saveState();
    closeMask('orderMask');
    showDone(order);
    renderOrders();
    renderDash();
  });

  /* ---------------- 완료 화면 ---------------- */
  var lastOrder = null;
  function showDone(order) {
    lastOrder = order;
    $('#doneNo').textContent = order.no;
    $('#doneAcct').textContent = state.payment.bank + ' ' + state.payment.account;
    $('#doneHolder').textContent = state.payment.holder;
    $('#doneAmount').textContent = won(order.total);
    $('#doneSender').textContent = order.buyerName;
    var noteEl = $('#doneNote');
    if (order.pay === 'bank') {
      $('#doneBankBox').style.display = '';
      var note = '입금이 확인되면 순서대로 출고합니다. 출고 시 송장번호를 문자로 알려 드립니다.';
      if (state.payment.cashReceipt) note += '\n' + state.payment.cashReceipt;
      noteEl.textContent = note;
    } else {
      $('#doneBankBox').style.display = 'none';
      var url = order.pay === 'store' ? state.payment.storeUrl : state.payment.kakaoUrl;
      var label = order.pay === 'store' ? '스마트스토어' : '카카오페이';
      if (url) {
        noteEl.innerHTML = '<b>' + label + '로 결제해 주세요.</b><br>' +
          '<a href="' + esc(url) + '" target="_blank" rel="noopener" style="color:#0d7a63;font-weight:800;text-decoration:underline">결제 페이지 열기 →</a><br>' +
          '<span style="color:#6b7785">결제를 마치면 주문 내용을 판매자에게 문자로 보내 주세요.</span>';
      } else {
        noteEl.textContent = '판매자에게 주문 내용을 문자로 보내 주세요.';
      }
    }
    openMask('doneMask');
  }

  function orderText(o, forSeller) {
    var lines = [];
    lines.push('[임금님 전복] ' + (forSeller ? '새 주문이 접수되었습니다.' : '주문서'));
    lines.push('주문번호: ' + o.no);
    lines.push('상품: ' + o.spec + ' · ' + o.kg + 'kg' + (o.gift ? ' + 선물용 포장' : '') + (o.brush ? ' + 손질 솔' : ''));
    lines.push('결제금액: ' + won(o.total) + ' (' + (PAY_LABEL[o.pay] || o.pay) + ')');
    if (o.pay === 'bank') lines.push('입금계좌: ' + state.payment.bank + ' ' + state.payment.account + ' (예금주 ' + state.payment.holder + ')');
    lines.push('받는 분: ' + o.recvName + ' / ' + o.recvPhone);
    lines.push('주소: ' + o.recvAddr + ' ' + (o.recvAddr2 || ''));
    if (o.buyerName !== o.recvName || o.buyerPhone !== o.recvPhone) lines.push('주문자: ' + o.buyerName + ' / ' + o.buyerPhone);
    if (o.wantDate) lines.push('배송 희망일: ' + o.wantDate);
    if (o.recvMemo) lines.push('배송 메시지: ' + o.recvMemo);
    if (forSeller) lines.push('접수: ' + fmtDateTime(o.at));
    return lines.join('\n');
  }

  function smsHref(phone, body) {
    var n = onlyDigits(phone);
    if (n.indexOf('0') === 0) n = '+82' + n.slice(1);
    return 'sms:' + n + '?body=' + encodeURIComponent(body);
  }
  function goSms(phone, body) {
    if (!phone || onlyDigits(phone).length < 9) { copyText(body).then(function (ok) { toast(ok ? '전화번호가 없어 주문 내용을 복사했습니다.' : '전화번호를 관리자 설정에서 먼저 넣어 주세요.'); }); return; }
    window.location.href = smsHref(phone, body);
  }

  $('#copyOrderBtn').addEventListener('click', function () {
    if (!lastOrder) return;
    copyText(orderText(lastOrder)).then(function (ok) { toast(ok ? '주문 내용을 복사했습니다. 문자나 카톡에 붙여 넣으세요.' : '복사가 막혔습니다. 화면의 내용을 직접 선택해 주세요.'); });
  });
  $('#smsSellerBtn').addEventListener('click', function () {
    if (!lastOrder) return;
    goSms(state.seller.phone, orderText(lastOrder, true));
  });
  $('#shareOrderBtn').addEventListener('click', function () {
    if (!lastOrder) return;
    var text = orderText(lastOrder, true);
    if (navigator.share) {
      navigator.share({ title: '임금님 전복 주문서 ' + lastOrder.no, text: text }).catch(function () { });
    } else {
      copyText(text).then(function (ok) { toast(ok ? '주문 내용을 복사했습니다. 카카오톡에 붙여 넣으세요.' : '공유를 지원하지 않는 브라우저입니다.'); });
    }
  });
  $('#goLookupBtn').addEventListener('click', function () {
    closeMask('doneMask');
    if (!lastOrder) return;
    document.getElementById('lookup').scrollIntoView({ behavior: 'smooth', block: 'start' });
    setLookupMode('no');
    $('#lookupNo').value = lastOrder.no;
    setTimeout(function () { doLookupByNo(lastOrder.no); }, 220);
  });

  /* =========================================================
     요리 상세
     ========================================================= */
  function openRecipe(key) {
    var r = RECIPES[key];
    if (!r) return;
    $('#recipeTitle').textContent = r.title;
    $('#recipeIcon').innerHTML = '<img src="' + esc(photoSrc(key)) + '" alt="' + esc(r.title) + '">' +
      '<span class="rh-ico"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#' + r.icon + '"/></svg></span>';
    $('#recipeBody').innerHTML = '' +
      '<p style="font-size:13.5px;color:#3f4d5a;line-height:1.7">' + esc(r.intro) + '</p>' +
      '<div><h3>재료</h3><div class="ing">' + r.ing.map(function (x) { return '<span>' + esc(x) + '</span>'; }).join('') + '</div></div>' +
      '<div><h3>조리 순서</h3><ol>' + r.steps.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ol></div>' +
      '<div class="tip"><b>팁.</b> ' + esc(r.tip) + '</div>';
    openMask('recipeMask');
  }
  $$('#recipeGrid .rcard').forEach(function (b) {
    b.addEventListener('click', function () { openRecipe(b.getAttribute('data-recipe')); });
  });

  /* =========================================================
     주문 조회
     ========================================================= */
  var lookupMode = 'no';
  function setLookupMode(mode) {
    lookupMode = mode;
    var isNo = mode === 'no';
    $('#segNo').classList.toggle('on', isNo);
    $('#segName').classList.toggle('on', !isNo);
    $('#segNo').setAttribute('aria-selected', isNo ? 'true' : 'false');
    $('#segName').setAttribute('aria-selected', isNo ? 'false' : 'true');
    $('#lookupNoForm').hidden = !isNo;
    $('#lookupNameForm').hidden = isNo;
    $('#lookupResult').innerHTML = '';
  }
  $('#segNo').addEventListener('click', function () { setLookupMode('no'); });
  $('#segName').addEventListener('click', function () { setLookupMode('name'); });

  function normNo(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }

  function statusBadge(st) {
    var cls = st === '입금대기' ? 'wait' : st === '입금완료' ? 'paid' : st === '발송준비' ? 'ready' : st === '발송완료' ? 'sent' : 'cancel';
    return '<span class="badge ' + cls + '">' + esc(st) + '</span>';
  }

  function orderCard(o) {
    var tl = ['입금대기', '입금완료', '발송준비', '발송완료'];
    var idx = tl.indexOf(o.status);
    var timeline = o.status === '취소'
      ? '<div class="timeline"><span class="cancel">취소된 주문</span></div>'
      : '<div class="timeline">' + tl.map(function (s, i) {
          return '<span class="' + (i <= idx ? 'on' : '') + '">' + s + '</span>';
        }).join('') + '</div>';
    return '' +
      '<div class="found-card">' +
        '<div class="fc-top"><div><div class="no">' + esc(o.no) + '</div><div class="meta">' + fmtDateTime(o.at) + ' 접수</div></div>' + statusBadge(o.status) + '</div>' +
        '<div class="body">' +
          '<div>' + esc(o.spec) + ' · ' + o.kg + 'kg' + (o.gift ? ' · 선물 포장' : '') + (o.brush ? ' · 손질 솔' : '') + '</div>' +
          '<div>받는 분 ' + esc(o.recvName) + ' · ' + esc(o.recvPhone) + '</div>' +
          (o.wantDate ? '<div>배송 희망일 ' + esc(o.wantDate) + '</div>' : '') +
          '<div><b>' + won(o.total) + '</b> · ' + (PAY_LABEL[o.pay] || o.pay) + '</div>' +
          (o.tracking ? '<div>택배 ' + esc(o.courier || '') + ' · ' + esc(o.tracking) + '</div>' : '') +
        '</div>' + timeline +
      '</div>';
  }

  function doLookupByNo(no) {
    var key = normNo(no);
    var box = $('#lookupResult');
    if (!key) { box.innerHTML = '<p class="empty">주문번호를 입력해 주세요.</p>'; return; }
    var hits = state.orders.filter(function (o) { return normNo(o.no) === key; });
    if (!hits.length) { box.innerHTML = '<p class="empty">해당 주문번호를 찾지 못했습니다. 주문 완료 화면의 번호를 다시 확인해 주세요.</p>'; return; }
    box.innerHTML = hits.map(orderCard).join('');
  }

  $('#lookupNoForm').addEventListener('submit', function (e) {
    e.preventDefault();
    doLookupByNo($('#lookupNo').value);
  });
  $('#lookupNameForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var name = $('#lookupName').value.trim();
    var last4 = onlyDigits($('#lookupPhone').value).slice(-4);
    var box = $('#lookupResult');
    if (!name || last4.length !== 4) { box.innerHTML = '<p class="empty">이름과 연락처 뒤 4자리를 입력해 주세요.</p>'; return; }
    var hits = state.orders.filter(function (o) {
      var nm = (o.buyerName === name || o.recvName === name);
      var ph = onlyDigits(o.buyerPhone).slice(-4) === last4 || onlyDigits(o.recvPhone).slice(-4) === last4;
      return nm && ph;
    });
    if (!hits.length) { box.innerHTML = '<p class="empty">일치하는 주문을 찾지 못했습니다. 이름과 연락처를 다시 확인해 주세요.</p>'; return; }
    box.innerHTML = hits.map(orderCard).join('');
  });

  /* =========================================================
     관리자 — 로그인/세션
     ========================================================= */
  function sessionValid() {
    var raw = store.get(SESSION_KEY) || store.sess.get(SESSION_KEY);
    if (!raw) return false;
    try {
      var s = JSON.parse(raw);
      return s && s.exp && Date.now() < s.exp;
    } catch (e) { return false; }
  }
  function newSession(remember) {
    var v = JSON.stringify({ exp: Date.now() + 12 * 60 * 60 * 1000 });
    if (remember) store.set(SESSION_KEY, v);
    else { store.del(SESSION_KEY); store.sess.set(SESSION_KEY, v); }
  }
  function clearSession() {
    store.del(SESSION_KEY);
    store.sess.del(SESSION_KEY);
  }

  function requestAdmin() {
    if (sessionValid()) openAdmin();
    else {
      $('#adminPw').value = '';
      $('#adminLoginErr').classList.remove('on');
      $('#adminPwHint').innerHTML = state.admin.pw === '1234'
        ? '처음이시면 기본 암호 <b>1234</b> 로 들어오신 뒤, [판매자 설정]에서 꼭 바꿔 주세요.'
        : '비밀번호를 잊으셨으면 이 브라우저의 저장 데이터를 지워야 합니다. 주문을 먼저 백업해 두세요.';
      openMask('adminMask');
    }
  }

  ['#navAdmin', '#quickAdmin', '#footAdmin', '#topAdminBtn'].forEach(function (sel) {
    var el = $(sel);
    if (el) el.addEventListener('click', function (e) { e.preventDefault(); requestAdmin(); });
  });

  $('#adminLoginForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var pw = $('#adminPw').value;
    if (pw === String(state.admin.pw)) {
      newSession($('#rememberAdmin').checked);
      closeMask('adminMask');
      openAdmin();
    } else {
      $('#adminLoginErr').classList.add('on');
      $('#adminPw').classList.add('bad');
      $('#adminPw').select();
    }
  });
  $('#adminPw').addEventListener('input', function () {
    this.classList.remove('bad');
    $('#adminLoginErr').classList.remove('on');
  });

  function openAdmin() {
    $('#adminPanel').classList.add('open');
    document.body.classList.add('locked');
    renderAdminAll();
    switchTab('dash');
    $('#adminPanel').scrollTop = 0;
  }
  function closeAdmin() {
    $('#adminPanel').classList.remove('open');
    if (!openMasks.length) document.body.classList.remove('locked');
    renderStorefront();
  }
  $('#adminLogout').addEventListener('click', function () {
    clearSession();
    closeAdmin();
    toast('로그아웃했습니다.');
  });
  $('#adminSiteBtn').addEventListener('click', function () { closeAdmin(); });

  function switchTab(name) {
    $$('#adminTabs button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-tab') === name); });
    $$('.admin-pane').forEach(function (p) { p.classList.toggle('on', p.id === 'pane-' + name); });
    if (name === 'dash') renderDash();
    if (name === 'orders') renderOrders();
    if (name === 'seller') fillSellerForm();
    if (name === 'products') renderProductEditors();
    if (name === 'photos') renderPhotoEditors();
    if (name === 'pay') fillPayForm();
    if (name === 'returns') fillReturnForm();
  }
  $('#adminTabs').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-tab]');
    if (b) switchTab(b.getAttribute('data-tab'));
  });

  /* =========================================================
     관리자 — 현황
     ========================================================= */
  function isToday(iso) {
    try { return todayStr(new Date(iso)) === todayStr(); } catch (e) { return false; }
  }

  function renderAdminAll() {
    renderDash();
    var today = state.orders.filter(function (o) { return isToday(o.at); });
    var wait = state.orders.filter(function (o) { return o.status === '입금대기'; }).length;
    $('#adminWho').textContent = '오늘 ' + today.length + '건 접수 · 입금대기 ' + wait + '건 · 전체 ' + state.orders.length + '건';
    renderPhotoEditors();
  }

  function renderDash() {
    var active = state.orders.filter(function (o) { return o.status !== '취소'; });
    var today = active.filter(function (o) { return isToday(o.at); });
    var sales = today.reduce(function (a, o) { return a + (Number(o.total) || 0); }, 0);
    var allSales = active.reduce(function (a, o) { return a + (Number(o.total) || 0); }, 0);
    var cnt = function (st) { return state.orders.filter(function (o) { return o.status === st; }).length; };

    $('#dSales').innerHTML = Number(sales).toLocaleString('ko-KR') + '<small>원</small>';
    $('#dToday').innerHTML = today.length + '<small>건</small>';
    $('#dWait').innerHTML = cnt('입금대기') + '<small>건</small>';
    $('#dReady').innerHTML = cnt('발송준비') + '<small>건</small>';
    $('#dTotal').innerHTML = state.orders.length + '<small>건</small>';
    $('#dPaid').innerHTML = cnt('입금완료') + '<small>건</small>';
    $('#dSent').innerHTML = cnt('발송완료') + '<small>건</small>';
    $('#dAllSales').innerHTML = Number(allSales).toLocaleString('ko-KR') + '<small>원</small>';

    var recent = state.orders.slice(0, 5);
    $('#dRecent').innerHTML = recent.length
      ? recent.map(orderCard).join('')
      : '<p class="empty">아직 주문이 없습니다. 고객이 주문서를 보내면 여기에 바로 쌓입니다.</p>';

    var rows = state.products.map(function (p) {
      var kg = active.filter(function (o) { return o.productId === p.id; }).reduce(function (a, o) { return a + (Number(o.kg) || 0); }, 0);
      return '<tr><td><b>' + esc(p.name) + '</b></td><td>' + won(priceOf(p)) + '</td><td>' + kg + 'kg</td><td>' + (p.stock ? '판매중' : '품절') + '</td></tr>';
    }).join('');
    $('#dTopTable').querySelector('tbody').innerHTML = rows;

    var cntAll = $('#cntAll');
    if (cntAll) cntAll.textContent = state.orders.length;
  }

  /* =========================================================
     관리자 — 주문 관리
     ========================================================= */
  var orderFilter = 'all';
  var orderQuery = '';

  function statusSelect(o) {
    return '<select class="inp" data-act="status">' + STATUSES.map(function (s) {
      return '<option' + (s === o.status ? ' selected' : '') + '>' + s + '</option>';
    }).join('') + '</select>';
  }
  function courierSelect(o) {
    var list = COURIERS.slice();
    if (o.courier && list.indexOf(o.courier) < 0) list.unshift(o.courier);
    return '<select class="inp" data-act="courier">' + list.map(function (c) {
      return '<option' + (c === (o.courier || '우체국택배') ? ' selected' : '') + '>' + c + '</option>';
    }).join('') + '</select>';
  }

  function adminOrderCard(o) {
    return '' +
      '<article class="admin-order" data-id="' + esc(o.no) + '">' +
        '<div class="ao-top">' +
          '<div><span class="ao-no">' + esc(o.no) + '</span> ' + statusBadge(o.status) + '</div>' +
          '<span class="ao-time">' + fmtDateTime(o.at) + '</span>' +
        '</div>' +
        '<div class="ao-body">' +
          '<div><span class="k">받는분</span>' + esc(o.recvName) + ' · ' + esc(o.recvPhone) + '</div>' +
          '<div><span class="k">주소</span>' + esc(o.recvAddr) + ' ' + esc(o.recvAddr2 || '') + '</div>' +
          '<div><span class="k">상품</span>' + esc(o.spec) + ' · ' + o.kg + 'kg' + (o.gift ? ' · 선물포장' : '') + (o.brush ? ' · 손질솔' : '') + '</div>' +
          '<div><span class="k">결제</span>' + (PAY_LABEL[o.pay] || o.pay) + ' · <b>' + won(o.total) + '</b></div>' +
          (o.wantDate ? '<div><span class="k">희망일</span>' + esc(o.wantDate) + '</div>' : '') +
          (o.recvMemo ? '<div><span class="k">메시지</span>' + esc(o.recvMemo) + '</div>' : '') +
          ((o.buyerName !== o.recvName || o.buyerPhone !== o.recvPhone) ? '<div><span class="k">주문자</span>' + esc(o.buyerName) + ' · ' + esc(o.buyerPhone) + '</div>' : '') +
        '</div>' +
        '<div class="ao-foot">' +
          statusSelect(o) + courierSelect(o) +
          '<input class="inp track" data-act="track" value="' + esc(o.tracking || '') + '" placeholder="송장번호">' +
          '<button class="btn small dark" type="button" data-act="save">저장</button>' +
        '</div>' +
        '<div class="ao-foot">' +
          '<button class="btn small ghost" type="button" data-act="copy-pay">입금 안내 복사</button>' +
          '<button class="btn small ghost" type="button" data-act="copy-ship">발송 안내 복사</button>' +
          '<button class="btn small ghost" type="button" data-act="sms-ship">문자 보내기</button>' +
          '<button class="btn small ghost" type="button" data-act="copy">주문 정보</button>' +
          '<button class="btn small ghost" type="button" data-act="del" style="color:#c8422f">삭제</button>' +
        '</div>' +
      '</article>';
  }

  function filteredOrders() {
    var q = orderQuery.trim().toLowerCase();
    return state.orders.filter(function (o) {
      if (orderFilter !== 'all' && o.status !== orderFilter) return false;
      if (!q) return true;
      var hay = [o.no, o.buyerName, o.buyerPhone, o.recvName, o.recvPhone, o.spec, o.recvAddr].join(' ').toLowerCase();
      return hay.indexOf(q) >= 0;
    });
  }

  function renderOrders() {
    var list = $('#adminOrderList');
    var rows = filteredOrders();
    list.innerHTML = rows.length ? rows.map(adminOrderCard).join('')
      : '<p class="empty">' + (state.orders.length ? '조건에 맞는 주문이 없습니다.' : '아직 주문이 없습니다.') + '</p>';
    var cntAll = $('#cntAll');
    if (cntAll) cntAll.textContent = state.orders.length;
    $$('#orderFilters button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-filter') === orderFilter); });
    renderAdminAll();
  }

  $('#orderFilters').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-filter]');
    if (!b) return;
    orderFilter = b.getAttribute('data-filter');
    renderOrders();
  });
  $('#adminSearchBtn').addEventListener('click', function () {
    orderQuery = $('#adminSearch').value;
    renderOrders();
  });
  $('#adminSearch').addEventListener('input', function () {
    orderQuery = this.value;
    renderOrders();
  });
  $('#adminSearch').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); orderQuery = this.value; renderOrders(); }
  });

  function payMessage(o) {
    return '[임금님 전복] 입금 안내\n주문번호: ' + o.no + '\n상품: ' + o.spec + ' ' + o.kg + 'kg' +
      '\n결제금액: ' + won(o.total) +
      '\n입금계좌: ' + state.payment.bank + ' ' + state.payment.account + ' (예금주 ' + state.payment.holder + ')' +
      '\n입금자명: ' + o.buyerName +
      (state.payment.guide ? '\n' + state.payment.guide : '');
  }
  function shipMessage(o) {
    return '[임금님 전복] 발송 안내\n주문번호: ' + o.no +
      '\n상품: ' + o.spec + ' ' + o.kg + 'kg' +
      '\n택배사: ' + (o.courier || '우체국택배') +
      (o.tracking ? '\n송장번호: ' + o.tracking : '') +
      '\n받는 분: ' + o.recvName +
      '\n산소팩에 담아 보냈습니다. 받으시면 바로 확인해 주세요. 감사합니다.';
  }

  function findOrder(no) {
    for (var i = 0; i < state.orders.length; i++) if (state.orders[i].no === no) return state.orders[i];
    return null;
  }

  $('#adminOrderList').addEventListener('click', function (e) {
    var btn = e.target.closest('button[data-act]');
    if (!btn) return;
    var card = btn.closest('.admin-order');
    if (!card) return;
    var o = findOrder(card.getAttribute('data-id'));
    if (!o) return;
    var act = btn.getAttribute('data-act');

    if (act === 'save') {
      var st = card.querySelector('select[data-act=status]').value;
      var courier = card.querySelector('select[data-act=courier]').value;
      var track = card.querySelector('input[data-act=track]').value.trim();
      o.status = st;
      o.courier = courier;
      o.tracking = track;
      saveState();
      renderOrders();
      renderDash();
      toast(o.no + ' 주문을 저장했습니다. (' + st + ')');
    } else if (act === 'copy') {
      copyText(orderText(o, true)).then(function (ok) { toast(ok ? '주문 정보를 복사했습니다.' : '복사가 막혔습니다.'); });
    } else if (act === 'copy-pay') {
      copyText(payMessage(o)).then(function (ok) { toast(ok ? '입금 안내문을 복사했습니다. 문자·카톡에 붙여 넣으세요.' : '복사가 막혔습니다.'); });
    } else if (act === 'copy-ship') {
      copyText(shipMessage(o)).then(function (ok) { toast(ok ? '발송 안내문을 복사했습니다. 문자·카톡에 붙여 넣으세요.' : '복사가 막혔습니다.'); });
    } else if (act === 'sms-ship') {
      goSms(o.recvPhone, shipMessage(o));
    } else if (act === 'del') {
      if (window.confirm(o.no + ' 주문을 목록에서 지울까요? 되돌릴 수 없습니다.')) {
        state.orders = state.orders.filter(function (x) { return x.no !== o.no; });
        saveState();
        renderOrders();
        renderDash();
        toast('주문을 삭제했습니다.');
      }
    }
  });

  /* =========================================================
     관리자 — 설정 폼
     ========================================================= */
  function fillSellerForm() {
    var s = state.seller;
    $('#sfShop').value = s.shopName || '';
    $('#sfOwner').value = s.owner || '';
    $('#sfOrigin').value = s.origin || '';
    $('#sfPhone').value = s.phone || '';
    $('#sfHours').value = s.hours || '';
    $('#sfEmail').value = s.email || '';
    $('#sfBiz').value = s.bizNo || '';
    $('#sfMailOrder').value = s.mailOrderNo || '';
  }
  $('#sellerSave').addEventListener('click', function () {
    var s = state.seller;
    s.shopName = $('#sfShop').value.trim() || '임금님 전복';
    s.owner = $('#sfOwner').value.trim();
    s.origin = $('#sfOrigin').value.trim();
    s.phone = $('#sfPhone').value.trim();
    s.hours = $('#sfHours').value.trim();
    s.email = $('#sfEmail').value.trim();
    s.bizNo = $('#sfBiz').value.trim();
    s.mailOrderNo = $('#sfMailOrder').value.trim();
    saveState();
    renderStorefront();
    renderAdminAll();
    toast('판매자 정보를 저장했습니다. 사이트에 바로 반영됩니다.');
  });

  $('#pwSave').addEventListener('click', function () {
    var cur = $('#pwCur').value;
    var n1 = $('#pwNew').value;
    var n2 = $('#pwNew2').value;
    if (cur !== String(state.admin.pw)) { toast('현재 비밀번호가 맞지 않습니다.'); $('#pwCur').focus(); return; }
    if (n1.length < 4) { toast('새 비밀번호는 4자 이상으로 정해 주세요.'); $('#pwNew').focus(); return; }
    if (n1 !== n2) { toast('새 비밀번호 확인이 다릅니다.'); $('#pwNew2').focus(); return; }
    state.admin.pw = n1;
    saveState();
    $('#pwCur').value = ''; $('#pwNew').value = ''; $('#pwNew2').value = '';
    toast('비밀번호를 바꿨습니다. 다음부터 새 비밀번호로 들어오세요.');
  });

  var prodBuffer = [];
  function renderProductEditors() {
    if (!prodBuffer.length) prodBuffer = deepClone(state.products);
    $('#sfGiftFee').value = String(Number(state.options.giftFee) || 0);
    $('#sfMaxKg').value = String(Number(state.options.maxKg) || 10);
    var box = $('#prodEditors');
    box.innerHTML = prodBuffer.map(function (p, i) {
      return '' +
        '<div style="border:1px solid var(--line);border-radius:12px;padding:13px" data-pedit="' + i + '">' +
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px">' +
            '<b style="font-size:14px">' + esc(p.name) + '</b>' +
            '<span class="badge ' + (p.stock ? 'paid' : 'out') + '">' + (p.stock ? '판매중' : '품절') + '</span>' +
          '</div>' +
          '<div class="form-grid two">' +
            '<div class="field"><label>규격명</label><input class="inp" data-f="name" value="' + esc(p.name) + '"></div>' +
            '<div class="field"><label>한 줄 설명</label><input class="inp" data-f="sub" value="' + esc(p.sub || '') + '"></div>' +
            '<div class="field"><label>정가 (원/1kg)</label><input class="inp" data-f="price" inputmode="numeric" value="' + esc(p.price) + '"></div>' +
            '<div class="field"><label>할인 판매가 (원/1kg)</label><input class="inp" data-f="sale" inputmode="numeric" value="' + esc(p.sale || '') + '" placeholder="비우면 정가로 판매"></div>' +
            '<div class="field"><label>재고 상태</label><select class="inp" data-f="stock"><option value="1"' + (p.stock ? ' selected' : '') + '>판매중</option><option value="0"' + (p.stock ? '' : ' selected') + '>품절</option></select></div>' +
            '<div class="field"><label>추천 메뉴 태그</label><input class="inp" data-f="menu" value="' + esc(p.menu || '') + '"></div>' +
            '<div class="field" style="grid-column:1/-1"><label>설명 문구</label><textarea class="inp" data-f="desc" style="min-height:70px">' + esc(p.desc || '') + '</textarea></div>' +
            '<div class="field" style="grid-column:1/-1"><label>대표 사진</label>' +
              '<div class="img-pick">' +
                '<div class="prev"><img src="' + esc(photoSrc(p.id)) + '" alt=""></div>' +
                '<input type="file" accept="image/*" data-photo="' + i + '" style="font-size:12px;max-width:100%">' +
                '<button class="btn small ghost" type="button" data-photo-clear="' + i + '"' + (p.img ? '' : ' disabled') + '>↺ 기본 사진 복원</button>' +
              '</div>' +
              '<span class="hint">가로 사진을 권합니다. 올리면 1000px로 줄여 저장하고, 비우면 기본 사진이 나옵니다.</span>' +
            '</div>' +
          '</div>' +
        '</div>';
    }).join('');

    box.onchange = function (e) {
      var f = e.target.closest('[data-f]');
      if (f) {
        var wrap = f.closest('[data-pedit]');
        var i = Number(wrap.getAttribute('data-pedit'));
        var key = f.getAttribute('data-f');
        if (key === 'stock') prodBuffer[i].stock = f.value === '1';
        else if (key === 'price' || key === 'sale') prodBuffer[i][key] = Number(onlyDigits(f.value)) || 0;
        else prodBuffer[i][key] = f.value;
        if (key === 'name') wrap.querySelector('b').textContent = f.value || '규격';
        if (key === 'stock') {
          var badge = wrap.querySelector('.badge');
          badge.textContent = f.value === '1' ? '판매중' : '품절';
          badge.className = 'badge ' + (f.value === '1' ? 'paid' : 'out');
        }
        return;
      }
      var ph = e.target.closest('[data-photo]');
      if (ph && ph.files && ph.files[0]) {
        var idx = Number(ph.getAttribute('data-photo'));
        readPhoto(ph.files[0], function (dataUrl) {
          prodBuffer[idx].img = dataUrl;
          reRenderPhoto(idx, dataUrl);
        });
      }
    };
    box.onclick = function (e) {
      var cl = e.target.closest('[data-photo-clear]');
      if (!cl) return;
      var idx = Number(cl.getAttribute('data-photo-clear'));
      prodBuffer[idx].img = '';
      reRenderPhoto(idx, '');
      var inp = box.querySelector('input[data-photo="' + idx + '"]');
      if (inp) inp.value = '';
    };
  }

  function reRenderPhoto(idx, dataUrl) {
    var p = prodBuffer[idx];
    var wrap = $('#prodEditors').querySelector('[data-pedit="' + idx + '"] .prev');
    var src = dataUrl || photoSrc(p ? p.id : '');
    if (wrap) wrap.innerHTML = src ? '<img src="' + esc(src) + '" alt="">' : '사진 없음';
    var cl = $('#prodEditors').querySelector('[data-photo-clear="' + idx + '"]');
    if (cl) cl.disabled = !dataUrl;
    toast(dataUrl ? '사진을 불러왔습니다. [상품 설정 저장]을 누르면 사이트에 반영됩니다.' : '기본 사진으로 돌렸습니다. 저장을 눌러 주세요.');
  }

  function readPhoto(file, cb, maxW) {
    if (!/^image\//.test(file.type)) { toast('이미지 파일만 올릴 수 있습니다.'); return; }
    if (file.size > 8 * 1024 * 1024) { toast('사진은 8MB 이하로 올려 주세요.'); return; }
    var reader = new FileReader();
    reader.onload = function () {
      var img = new Image();
      img.onload = function () {
        var max = maxW || 900;
        var w = img.width, h = img.height;
        if (Math.max(w, h) > max) {
          var k = max / Math.max(w, h);
          w = Math.round(w * k); h = Math.round(h * k);
        }
        var cv = document.createElement('canvas');
        cv.width = w; cv.height = h;
        cv.getContext('2d').drawImage(img, 0, 0, w, h);
        var out;
        try { out = cv.toDataURL('image/jpeg', 0.82); } catch (err) { out = reader.result; }
        cb(out);
      };
      img.onerror = function () { toast('사진을 읽지 못했습니다.'); };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  }

  /* =========================================================
     관리자 — 사이트 사진(히어로·상품·요리·포장)
     ========================================================= */
  function photoBytes() {
    var n = 0;
    Object.keys(PHOTO_DEFS).forEach(function (k) {
      if (!hasCustomPhoto(k)) return;
      var s = photoSrc(k) || '';
      if (s.indexOf('data:') === 0) n += Math.round(s.length * 0.75);
    });
    return n;
  }

  function renderPhotoEditors() {
    var box = $('#photoEditors');
    if (!box) return;
    box.innerHTML = Object.keys(PHOTO_DEFS).map(function (key) {
      var def = PHOTO_DEFS[key];
      var custom = hasCustomPhoto(key);
      return '' +
        '<div class="photo-item" data-pkey="' + esc(key) + '">' +
          '<div class="pi-top"><b>' + esc(def.label) + '</b><span class="badge ' + (custom ? 'paid' : 'out') + '">' + (custom ? '내 사진' : '기본 사진') + '</span></div>' +
          '<div class="pi-prev"><img src="' + esc(photoSrc(key)) + '" alt="' + esc(def.label) + '" loading="lazy"></div>' +
          '<span class="pi-hint">' + esc(def.hint || '') + ' · 8MB 이하</span>' +
          '<label class="pi-upload">📷 사진 올리기<input type="file" accept="image/*" data-pup="' + esc(key) + '"></label>' +
          '<button class="btn small ghost" type="button" data-preset="' + esc(key) + '"' + (custom ? '' : ' disabled') + '>↺ 기본 사진 복원</button>' +
        '</div>';
    }).join('');
    var n = Object.keys(PHOTO_DEFS).filter(function (k) { return hasCustomPhoto(k); }).length;
    var u = $('#photoUsage');
    if (u) {
      u.textContent = n
        ? '내 사진 ' + n + '장 · 약 ' + Math.round(photoBytes() / 1024).toLocaleString('ko-KR') + 'KB (이 브라우저에 저장, 백업 JSON에 포함)'
        : '지금은 모두 기본 사진입니다. 사진을 올리면 히어로·상품 카드·요리·포장에 바로 반영됩니다.';
    }
  }

  function setPhoto(key, dataUrl) {
    var def = PHOTO_DEFS[key];
    if (!def) return false;
    var prev;
    if (def.product) {
      var p = productById(def.product);
      if (!p) return false;
      prev = p.img || '';
      p.img = dataUrl;
    } else {
      if (!state.photos) state.photos = {};
      prev = state.photos[key] || '';
      if (dataUrl) state.photos[key] = dataUrl;
      else delete state.photos[key];
    }
    if (!saveState()) {
      if (def.product) {
        var p2 = productById(def.product);
        if (p2) p2.img = prev;
      } else if (prev) state.photos[key] = prev;
      else delete state.photos[key];
      renderProducts();
      renderPhotos();
      toast('저장 공간이 부족해 사진을 넣지 못했습니다. 사진 수를 줄이거나 백업 후 정리해 주세요.');
      return false;
    }
    if (def.product) {
      var bi = -1;
      for (var i = 0; i < prodBuffer.length; i++) if (prodBuffer[i].id === def.product) { bi = i; break; }
      if (bi >= 0) {
        prodBuffer[bi].img = dataUrl;
        var edBox = $('#prodEditors');
        var pv = edBox && edBox.querySelector('[data-pedit="' + bi + '"] .prev');
        if (pv) pv.innerHTML = '<img src="' + esc(photoSrc(def.product)) + '" alt="">';
        var pc = edBox && edBox.querySelector('[data-photo-clear="' + bi + '"]');
        if (pc) pc.disabled = !dataUrl;
      }
    }
    renderProducts();
    renderPhotos();
    renderPhotoEditors();
    toast(dataUrl ? def.label + '을(를) 바꿨습니다. 사이트에 바로 반영됩니다.' : def.label + '을(를) 기본 사진으로 되돌렸습니다.');
    return true;
  }

  (function bindPhotoPane() {
    var box = $('#photoEditors');
    if (!box) return;
    box.addEventListener('change', function (e) {
      var inp = e.target.closest('[data-pup]');
      if (!inp || !inp.files || !inp.files[0]) return;
      var key = inp.getAttribute('data-pup');
      readPhoto(inp.files[0], function (dataUrl) {
        if (!setPhoto(key, dataUrl)) inp.value = '';
      }, 1000);
    });
    box.addEventListener('click', function (e) {
      var b = e.target.closest('[data-preset]');
      if (!b) return;
      setPhoto(b.getAttribute('data-preset'), '');
    });
    var all = $('#photoResetAll');
    if (all) all.addEventListener('click', function () {
      var n = Object.keys(PHOTO_DEFS).filter(function (k) { return hasCustomPhoto(k); }).length;
      if (!n) { toast('이미 모두 기본 사진입니다.'); return; }
      if (!window.confirm('올린 사진 ' + n + '장을 모두 지우고 기본 사진으로 되돌릴까요?')) return;
      Object.keys(PHOTO_DEFS).forEach(function (k) {
        var def = PHOTO_DEFS[k];
        if (!hasCustomPhoto(k)) return;
        if (def.product) { var p = productById(def.product); if (p) p.img = ''; }
        else delete state.photos[k];
      });
      prodBuffer = [];
      saveState();
      renderProducts();
      renderPhotos();
      renderPhotoEditors();
      renderProductEditors();
      toast('모든 사진을 기본 사진으로 되돌렸습니다.');
    });
  })();

  $('#prodSave').addEventListener('click', function () {
    // 화면 입력을 버퍼로 한 번 더 긁어온다
    $$('#prodEditors [data-pedit]').forEach(function (wrap, i) {
      var p = prodBuffer[i];
      if (!p) return;
      var g = function (sel) { var el = wrap.querySelector(sel); return el ? el.value : ''; };
      p.name = g('[data-f=name]').trim() || p.name;
      p.sub = g('[data-f=sub]').trim();
      p.price = Number(onlyDigits(g('[data-f=price]'))) || 0;
      p.sale = Number(onlyDigits(g('[data-f=sale]'))) || 0;
      p.stock = wrap.querySelector('[data-f=stock]').value === '1';
      p.menu = g('[data-f=menu]').trim();
      p.desc = g('[data-f=desc]').trim();
      if (p.sale && p.price && p.sale > p.price) p.sale = p.price;
    });
    state.products = deepClone(prodBuffer);
    state.options.giftFee = Number(onlyDigits($('#sfGiftFee').value)) || 0;
    state.options.maxKg = Math.max(1, Number(onlyDigits($('#sfMaxKg').value)) || 10);
    saveState();
    renderProductEditors();
    renderStorefront();
    renderDash();
    toast('상품 설정을 저장했습니다. 가격·품절이 사이트에 바로 반영됩니다.');
  });

  function fillPayForm() {
    var p = state.payment;
    $('#pfBank').value = p.bank || '';
    $('#pfAccount').value = p.account || '';
    $('#pfHolder').value = p.holder || '';
    $('#pfGuide').value = p.guide || '';
    $('#pfCash').value = p.cashReceipt || '';
    $('#pfStore').value = p.storeUrl || '';
    $('#pfKakao').value = p.kakaoUrl || '';
    $('#pfShipFee').value = String(Number(p.shipFee) || 0);
    $('#pfFreeOver').value = String(Number(p.freeOver) || 0);
  }
  $('#paySave').addEventListener('click', function () {
    var p = state.payment;
    p.bank = $('#pfBank').value.trim() || '농협';
    p.account = $('#pfAccount').value.trim();
    p.holder = $('#pfHolder').value.trim();
    p.guide = $('#pfGuide').value.trim();
    p.cashReceipt = $('#pfCash').value.trim();
    p.storeUrl = $('#pfStore').value.trim();
    p.kakaoUrl = $('#pfKakao').value.trim();
    p.shipFee = Number(onlyDigits($('#pfShipFee').value)) || 0;
    p.freeOver = Number(onlyDigits($('#pfFreeOver').value)) || 0;
    saveState();
    renderStorefront();
    renderPayOptions();
    toast('결제·배송 설정을 저장했습니다. 주문서에 바로 반영됩니다.');
  });

  function fillReturnForm() {
    var r = state.returns;
    $('#rfAddr').value = r.address || '';
    $('#rfFee').value = String(Number(r.fee) || 0);
    $('#rfPolicy').value = r.policy || '';
    $('#rfRules').value = (r.rules || []).join('\n');
  }
  $('#returnSave').addEventListener('click', function () {
    var r = state.returns;
    r.address = $('#rfAddr').value.trim();
    r.fee = Number(onlyDigits($('#rfFee').value)) || 0;
    r.policy = $('#rfPolicy').value.trim();
    r.rules = $('#rfRules').value.split('\n').map(function (x) { return x.trim(); }).filter(Boolean);
    saveState();
    renderStorefront();
    toast('반품·교환 설정을 저장했습니다.');
  });

  /* =========================================================
     CSV / 백업
     ========================================================= */
  function csvCell(v) {
    var s = String(v == null ? '' : v);
    if (/[",\n\r]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }
  function ordersCsv() {
    var head = ['주문번호', '접수일시', '입금상태', '받는분', '받는분 연락처', '주소', '상세주소', '우편번호',
      '주문자', '주문자 연락처', '규격', '수량(kg)', '선물포장', '손질솔', '배송희망일', '배송메시지',
      '결제방법', '상품금액', '포장추가금', '배송비', '총결제금액', '택배사', '송장번호', '관리메모'];
    var rows = [head.map(csvCell).join(',')];
    state.orders.forEach(function (o) {
      rows.push([
        o.no, fmtDateTime(o.at), o.status, o.recvName, o.recvPhone, o.recvAddr, o.recvAddr2 || '', '',
        o.buyerName, o.buyerPhone, o.spec, o.kg, o.gift ? 'Y' : '', o.brush ? 'Y' : '', o.wantDate || '',
        o.recvMemo || '', PAY_LABEL[o.pay] || o.pay, o.productTotal, o.giftFee || 0, o.shipFee || 0, o.total,
        o.courier || '', o.tracking || '', o.memo || ''
      ].map(csvCell).join(','));
    });
    return '\uFEFF' + rows.join('\r\n') + '\r\n';
  }

  function downloadCsv() {
    if (!state.orders.length) { toast('내려받을 주문이 없습니다.'); return; }
    download('임금님전복_주문내역_' + todayStr().replace(/-/g, '') + '.csv', ordersCsv(), 'text/csv;charset=utf-8');
    toast('주문 내역 CSV를 내려받았습니다. 엑셀에서 바로 열립니다.');
  }
  function downloadJson() {
    download('임금님전복_백업_' + todayStr().replace(/-/g, '') + '.json', JSON.stringify(state, null, 2), 'application/json');
    toast('전체 데이터를 백업했습니다.');
  }
  ['#csvBtn', '#dashCsvBtn'].forEach(function (s) { var el = $(s); if (el) el.addEventListener('click', downloadCsv); });
  ['#jsonBtn', '#dashJsonBtn'].forEach(function (s) { var el = $(s); if (el) el.addEventListener('click', downloadJson); });

  function pickBackup() {
    var inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = 'application/json,.json';
    inp.style.display = 'none';
    inp.addEventListener('change', function () {
      var f = inp.files && inp.files[0];
      if (f) restoreBackup(f);
      inp.remove();
    });
    document.body.appendChild(inp);
    inp.click();
  }
  function restoreBackup(file) {
    var r = new FileReader();
    r.onload = function () {
      var parsed;
      try { parsed = JSON.parse(r.result); } catch (e) { toast('백업 파일을 읽지 못했습니다. JSON 파일이 맞는지 확인해 주세요.'); return; }
      if (!parsed || !Array.isArray(parsed.products) || !Array.isArray(parsed.orders)) {
        toast('임금님 전복 백업 파일이 아닙니다.');
        return;
      }
      if (!window.confirm('백업 파일로 복원할까요?\n지금 이 브라우저의 주문 ' + state.orders.length + '건과 설정이 백업 내용으로 바뀝니다.')) return;
      var keepPw = state.admin.pw;
      state = mergeState(parsed);
      state.admin.pw = keepPw;
      saveState();
      prodBuffer = [];
      renderStorefront();
      renderAdminAll();
      renderOrders();
      fillSellerForm();
      renderProductEditors();
      fillPayForm();
      fillReturnForm();
      toast('백업을 복원했습니다. (관리자 비밀번호는 그대로입니다)');
    };
    r.onerror = function () { toast('파일을 읽지 못했습니다.'); };
    r.readAsText(file);
  }
  ['#jsonRestoreBtn', '#dashRestoreBtn'].forEach(function (s) { var el = $(s); if (el) el.addEventListener('click', pickBackup); });

  /* =========================================================
     초기화
     ========================================================= */
  function init() {
    renderStorefront();
    renderOrders();
    setLookupMode('no');
    $('#agree').checked = false;

    // 상품 카드 주문 버튼 (위임)
    $('#productGrid').addEventListener('click', function (e) {
      var b = e.target.closest('[data-order]');
      if (!b) return;
      openOrder(b.getAttribute('data-order'));
    });
    $('#mcOrder').addEventListener('click', function () {
      var p = activeProducts()[0];
      if (p) openOrder(p.id);
    });

    // 모바일 하단 바
    var cta = $('#mobileCta');
    var onScroll = function () {
      if (window.innerWidth >= 940) { cta.classList.remove('show'); return; }
      var show = window.scrollY > 360 && !openMasks.length && !$('#adminPanel').classList.contains('open');
      cta.classList.toggle('show', show);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    setInterval(onScroll, 900);

    // 다른 탭에서 주문/설정이 바뀌면 반영 (실시간 집계)
    window.addEventListener('storage', function (ev) {
      if (ev.key !== LS_KEY) return;
      state = loadState();
      renderStorefront();
      renderOrders();
      renderDash();
      toast('다른 창에서 주문·설정이 바뀌어 새로 불러왔습니다.');
    });

    // 로그인 상태면 관리자 진입 표시만 (자동으로 열지는 않음)
    if (sessionValid()) {
      $$('#navAdmin, #quickAdmin').forEach(function (a) { a.classList.add('on'); });
    }
  }

  init();
})();
</script>
</body>
</html>
