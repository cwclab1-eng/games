<script>
/* =========================================================
   기본 사진 목록
   - 관리자가 [관리자 → 사진]에서 새 사진을 올리면 그 사진이,
     올린 사진이 없으면 여기 기본 사진이 사이트에 나옵니다.
   - product 가 적힌 항목은 상품 사진이라 상품 정보(img)에 저장됩니다.
   - build.py 가 단독 실행본을 만들 때 이 경로들을 base64 사진으로 바꿔 넣습니다.
   ========================================================= */
window.JW_PHOTOS = {
  hero:     { src: 'images/hero.jpg',     label: '히어로 대표 사진',     hint: '첫 화면 큰 사진 · 가로 사진 권장' },
  p67:      { src: 'images/p67.jpg',      label: '6~7미 상품 사진',      hint: '상품 카드 · 가로 16:10', product: 'p67' },
  p89:      { src: 'images/p89.jpg',      label: '8~9미 상품 사진',      hint: '상품 카드 · 가로 16:10', product: 'p89' },
  p10:      { src: 'images/p10.jpg',      label: '10미 이상 상품 사진',  hint: '상품 카드 · 가로 16:10', product: 'p10' },
  hoe:      { src: 'images/hoe.jpg',      label: '전복회 사진',          hint: '요리 카드·레시피' },
  butter:   { src: 'images/butter.jpg',   label: '전복버터구이 사진',    hint: '요리 카드·레시피' },
  porridge: { src: 'images/porridge.jpg', label: '전복죽 사진',          hint: '요리 카드·레시피' },
  soup:     { src: 'images/soup.jpg',     label: '전복미역국 사진',      hint: '요리 카드·레시피' },
  steam:    { src: 'images/steam.jpg',    label: '전복찜 사진',          hint: '요리 카드·레시피' },
  packing:  { src: 'images/packing.jpg',  label: '포장·배송 사진',       hint: '산소 싱싱팩·아이스박스 · 가로 사진' }
};
</script>
