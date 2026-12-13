<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Казань · Недвижимость · Новоселье</title>
<link rel="preconnect" href="https://googleapis.com">
<link rel="preconnect" href="https://gstatic.com" crossorigin>
<link href="https://googleapis.com/css2?family=Caveat:wght@600&family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { scroll-behavior: smooth; }

  #zayavka, #rynok, #o-nas, #ceny, #kontakty, #strahovanie, #design {
    scroll-margin-top: 120px;
  }

  body {
    font-family: 'Inter', system-ui, sans-serif;
    color: #e8e6e0;
    background: #0a0c0d;
    min-height: 100vh;
    line-height: 1.7;
    position: relative;
  }

  body::before {
    content: "";
    position: fixed;
    inset: 0;
    background: url('kazan.jpg') center/cover no-repeat;
    filter: blur(3px) brightness(0.7) saturate(1.1);
    transform: scale(1.05);
    z-index: -2;
  }
  body::after {
    content: "";
    position: fixed;
    inset: 0;
    background: linear-gradient(180deg, rgba(10,12,13,0.55) 0%, rgba(10,12,13,0.75) 100%);
    z-index: -1;
  }

  .top-menu {
    position: sticky;
    top: 0;
    z-index: 100;
    display: flex;
    justify-content: center;
    gap: 28px;
    padding: 22px 20px;
    background: rgba(10,12,13,0.85);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border-bottom: 1px solid rgba(197, 168, 90, 0.15);
    flex-wrap: wrap;
  }
  .top-menu a {
    color: #c5c2b8;
    text-decoration: none;
    font-size: 13px;
    letter-spacing: 2px;
    text-transform: uppercase;
    font-weight: 500;
    transition: color 0.3s;
    position: relative;
  }
  .top-menu a:hover { color: #c5a85a; }
  .top-menu a:hover::after {
    content: "";
    position: absolute;
    bottom: -6px;
    left: 0;
    right: 0;
    height: 1px;
    background: #c5a85a;
  }

  .hero {
    text-align: center;
    padding: 100px 20px 70px;
    max-width: 900px;
    margin: 0 auto;
  }
  .hero .eyebrow {
    color: #c5a85a;
    font-size: 13px;
    letter-spacing: 4px;
    text-transform: uppercase;
    margin-bottom: 28px;
    font-weight: 600;
  }
  .hero .eyebrow .glow {
    font-size: 32px;
    font-weight: 800;
    color: #c5a85a;
    letter-spacing: 0;
    text-shadow:
      0 0 4px rgba(197, 168, 90, 0.7),
      0 0 10px rgba(197, 168, 90, 0.35);
    margin-right: 6px;
    display: inline-block;
    transform: translateY(2px);
  }
  .hero h1 {
    font-size: 64px;
    font-weight: 700;
    line-height: 1.1;
    color: #f0ede5;
    letter-spacing: -1.5px;
    margin-bottom: 24px;
  }
  .hero h1 em {
    font-style: normal;
    color: #c5a85a;
    font-weight: 700;
  }
  .hero .lead {
    font-size: 17px;
    color: #c5c2b8;
    max-width: 620px;
    margin: 0 auto 40px;
    font-weight: 300;
    line-height: 1.8;
  }
  .hero .divider {
    width: 60px;
    height: 1px;
    background: #c5a85a;
    margin: 40px auto 0;
  }

  .container {
    max-width: 1080px;
    margin: 0 auto;
    padding: 0 24px;
  }

  .panel {
    background: rgba(20, 23, 25, 0.75);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border: 1px solid rgba(197, 168, 90, 0.12);
    border-top: 2px solid #c5a85a;
    border-radius: 4px;
    padding: 36px;
    margin-bottom: 24px;
  }

  .section-title {
    font-size: 28px;
    font-weight: 700;
    color: #f0ede5;
    margin-bottom: 8px;
    letter-spacing: -0.5px;
    text-align: center;
  }
  .section-title em {
    font-style: normal;
    color: #c5a85a;
    font-weight: 700;
  }
  .section-sub {
    color: #c5c2b8;
    font-size: 14px;    
    text-align: center;
    margin-bottom: 28px;
    font-weight: 300;
  }

  .btn-gold {
    padding: 14px 32px;
    background: #c5a85a;
    color: #0a0c0d;
    border: 0;
    font-family: inherit;
    font-size: 12px;
    letter-spacing: 2px;
    text-transform: uppercase;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.3s;
    border-radius: 4px;
  }
  .btn-gold:hover {
    background: #d4b96a;
    transform: translateY(-1px);
  }

  .two-cols {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
    margin-bottom: 24px;
  }
  @media (max-width: 760px) {
    .two-cols { grid-template-columns: 1fr; }
    .hero h1 { font-size: 38px; letter-spacing: -0.5px; }
    .top-menu { gap: 16px; padding: 14px 12px; }
    .top-menu a { font-size: 11px; letter-spacing: 1px; }
    .panel { padding: 24px; }
    .section-title { font-size: 26px; }
  }

  .form-row {
    display: flex;
    gap: 10px;
    margin-bottom: 10px;
  }
  .form-row input, textarea {
    flex: 1;
    padding: 14px 16px;
    background: rgba(10, 12, 13, 0.6);
    border: 1px solid rgba(197, 168, 90, 0.2);
    color: #f0ede5;
    font-family: inherit;
    font-size: 14px;
    outline: none;
    width: 100%;
    border-radius: 4px;
  }
  .form-row input:focus, textarea:focus { border-color: #c5a85a; }
  textarea { margin-bottom: 14px; resize: vertical; font-family: inherit; }

  .market-item {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    padding: 14px 0;
    border-bottom: 1px solid rgba(197, 168, 90, 0.1);
    font-size: 14px;
  }
  .market-item:last-child { border-bottom: none; }
  .market-label { color: #c5c2b8; font-weight: 300; }
  .market-value {
    color: #f0ede5;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.3px;
  }
  .market-value em {
    color: #c5a85a;
    font-style: normal;
    font-size: 13px;
    font-weight: 500;
    margin-right: 4px;
    text-transform: uppercase;
    letter-spacing: 1px;
  }

  .section {
    padding: 80px 24px;
    max-width: 1080px;
    margin: 0 auto;
  }

  .about-text {
    font-size: 16px;
    color: #c5c2b8;
    font-weight: 300;
    line-height: 1.9;
    max-width: 720px;
    margin: 0 auto;
    text-align: center;
  }
  .about-text p { margin-bottom: 20px; }
  .about-text strong { color: #f0ede5; font-weight: 600; }

  .prices-block {
    margin-top: 40px;
    padding: 48px 40px;
    background: rgba(20, 23, 25, 0.75);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border: 1px solid rgba(197, 168, 90, 0.15);
    border-top: 2px solid #c5a85a;
    border-radius: 4px;
  }
  .prices-sub {
    color: #c5c2b8;
    font-size: 14px;
    margin-bottom: 32px;
    text-align: center;
    font-weight: 300;
  }
  .prices-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    margin-top: 20px;
  }
  @media (max-width: 900px) {
    .prices-grid { grid-template-columns: repeat(2, 1fr); }
  }
  @media (max-width: 600px) {
    .prices-grid { grid-template-columns: 1fr; }
  }

  .price-card {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 24px 22px;
    background: rgba(10, 12, 13, 0.5);
    border: 1px solid rgba(197, 168, 90, 0.15);
    border-radius: 4px;
    transition: all 0.3s;
    min-height: 180px;
    text-align: center;
    align-items: center;
  }
  .price-card:hover {
    border-color: rgba(197, 168, 90, 0.5);
    transform: translateY(-2px);
  }
  .price-card.featured {
    background: rgba(197, 168, 90, 0.06);
    border: 1px solid rgba(197, 168, 90, 0.4);
    border-top: 2px solid #c5a85a;
  }
  .price-card-head h4 {
    font-size: 16px;
    font-weight: 700;
    color: #eeebe3;
    margin-bottom: 8px;
    letter-spacing: -0.2px;
    text-align: center;
  }
  .price-card-head p {
    font-size: 13px;
    color: #c5c2b8;
    font-weight: 300;
    line-height: 1.6;
    margin-bottom: 20px;
    text-align: center;
  }
  .price-card-value {
    font-size: 22px;
    font-weight: 700;
    color: #c5a85a;
    letter-spacing: -0.3px;
    margin-top: auto;
    line-height: 1.2;
    text-align: center;
  }
  .price-card-value.free { color: #7ddc7d; }
  .price-card-value small {
    display: block;
    font-size: 12px;
    font-weight: 400;
    color: #9a9790;
    margin-top: 4px;
    letter-spacing: 0;
  }

  .contacts-block { text-align: center; }
  .contact-item {
    display: inline-block;
    margin: 16px 32px;
    color: #c5c2b8;
    text-decoration: none;
    font-size: 15px;
    font-weight: 400;
    transition: color 0.3s;
  }
  .contact-item:hover { color: #c5a85a; }
  .contact-item .label {
    display: block;
    color: #5a5852;
    font-size: 11px;
    letter-spacing: 2px;
    text-transform: uppercase;
    margin-bottom: 6px;
    font-weight: 500;
  }

  footer {
    padding: 40px 24px;
    text-align: center;
    color: #5a5852;
    font-size: 12px;
    letter-spacing: 1px;
    border-top: 1px solid rgba(197, 168, 90, 0.1);
    margin-top: 0;
  }

  .eyebrow-line {
    color: #c5a85a;
    font-size: 11px;
    letter-spacing: 5px;
    text-transform: uppercase;
    margin-bottom: 16px;
    font-weight: 600;
  }

  @media (max-width: 760px) {
    h2.section-title,
    .prices-block > h2.section-title,
    .prices-block > h3.section-title {
      font-size: clamp(22px, 6.7vw, 26px) !important;
      line-height: 1.25;
      font-weight: 700;
      text-align: center !important;
      letter-spacing: -0.4px;
      margin-bottom: 12px;
    }
    #o-nas .section-title, .section-title {
      font-size: clamp(22px, 6.7vw, 26px) !important;
    }
    .prices-block {
      padding: clamp(24px, 6vw, 32px) clamp(16px, 5vw, 24px) !important;
    }
    body::before {
      background-position: 20% center !important;
    }
    #o-nas .ip-info { line-height: 1.45 !important; }
    #o-nas .ip-role {
      display: block;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 1.5px;
      color: #c5a85a;
      margin-bottom: 4px;
    }
    #o-nas .ip-dash { display: none; }
    #o-nas .ip-status {
      display: block;
      font-size: 15px;
      opacity: 0.9;
    }
    #o-nas .ip-name {
Используйте код с осторожностью.
display: block;
font-size: 17px;
margin-top: 2px;
}
.eyebrow-line {
text-align: left !important;
justify-content: flex-start !important;
}
.mob-break {
display: block !important;
width: 100% !important;
margin-top: 4px !important;
}
}
h2.section-title { text-align: center !important; }
:root { --sp: 60px; }
.section, .prices-block {
padding-top: var(--sp) !important;
padding-bottom: var(--sp) !important;
margin-top: var(--sp) !important;
margin-bottom: var(--sp) !important;
margin-left: auto !important;
margin-right: auto !important;
}
.hero { padding-bottom: var(--sp) !important; }
.panel, .two-cols { margin-bottom: 0 !important; }
.two-cols > .panel { padding-bottom: 36px !important; }
#ceny, #design {
height: 0 !important;
min-height: 0 !important;
margin: 0 !important;
padding: 0 !important;
scroll-margin-top: 100px;
}
#zayavka, #rynok, #o-nas, #ceny, #kontakty, #strahovanie, #design {
scroll-margin-top: 100px;
}
@media (max-width: 760px) {
:root { --sp: 40px; }
#zayavka, #rynok, #o-nas, #ceny, #kontakty, #strahovanie, #design {
scroll-margin-top: 70px;
}
body > .prices-block {
width: calc(100% - 48px) !important;
max-width: none !important;
margin-left: auto !important;
margin-right: auto !important;
}
#design + .prices-block ul {
grid-template-columns: minmax(0, 1fr) !important;
}
}
.design-list-disclosure {
margin-top: 14px;
border: 1px solid rgba(197, 168, 90, 0.35);
border-radius: 4px;
background: rgba(197, 168, 90, 0.04);
overflow: hidden;
}
.design-list-disclosure > summary {
display: flex;
align-items: center;
justify-content: space-between;
gap: 12px;
padding: 13px 16px;
color: #c5a85a;
font-size: 14px;
line-height: 1.4;
font-weight: 600;
cursor: pointer;
list-style: none;
}
.design-list-disclosure > summary::-webkit-details-marker { display: none; }
.design-list-disclosure > summary::after {
content: "+";
flex: 0 0 auto;
font-size: 22px;
line-height: 1;
font-weight: 400;
}
.design-list-disclosure[open] > summary::after { content: "−"; }
.design-list-disclosure > summary:focus-visible {
outline: 2px solid #c5a85a;
outline-offset: -3px;
}
.design-list-close-label { display: none; }
.design-list-disclosure[open] .design-list-open-label { display: none; }
.design-list-disclosure[open] .design-list-close-label { display: inline; }
.design-list-disclosure > ul { margin: 0; padding: 0 16px 16px; }
#design + .prices-block .design-list-disclosure:not([open]) > ul { display: none !important; }
(function(m,e,t,r,i,k,a){
m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};
m[i].l=1*new Date();
for (var j = 0; j < document.scripts.length; j++) {if (document.scripts[j].src === r) { return; }}
k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)
})(window, document,'script','yandex.ru', 'ym');
ym(114781937, 'init', {ssr:true, webvisor:true, clickmap:true, ecommerce:"dataLayer", referrer: document.referrer, url: location.href, accurateTrackBounce:true, trackLinks:true});

#fullscreen-overlay {
display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.9); z-index: 9999; align-items: center; justify-content: center; cursor: zoom-out;
}
#fullscreen-overlay img {
max-width: 100%; max-height: 100%; object-fit: contain;
}





function openFullscreen(src) {
document.getElementById('fullscreen-img').src = src;
document.getElementById('fullscreen-overlay').style.display = 'flex';
}


(function () {
const photos = [
'portfolio/work_1.jpg?v=2',
'portfolio/work_2.jpg?v=2',
'portfolio/work_3.jpg?v=2',
'portfolio/work_4.jpg?v=2',
'portfolio/work_5.jpg?v=2'
];
const totalSlides = photos.length + 1;
let currentIndex = 0;
const overlay = document.createElement('div');
overlay.id = 'custom-lightbox';
overlay.style.cssText = 'display:none; position:fixed; inset:0; z-index:99999; background:rgba(10,12,14,0.95); backdrop-filter:blur(8px); align-items:center; justify-content:center; user-select:none;';
overlay.innerHTML = `

×
‹
Портфолио
Хотите увидеть больше проектов?
Полный альбом наших реализованных интерьеров доступен в группе ВКонтакте
Смотреть все работы в ВК


›
`;
document.body.appendChild(overlay);
const lbImg = document.getElementById('lb-img');
const lbVkCard = document.getElementById('lb-vk-card');
const lbCounter = document.getElementById('lb-counter');
function showSlide(index) {
if (index < 0) index = totalSlides - 1;
if (index >= totalSlides) index = 0;
currentIndex = index;
lbCounter.textContent = (currentIndex + 1) + ' / ' + totalSlides;
if (currentIndex === photos.length) {
lbImg.style.display = 'none';
lbVkCard.style.display = 'flex';
} else {
lbVkCard.style.display = 'none';
lbImg.style.display = 'block';
lbImg.src = photos[currentIndex];
}
}
function closeLightbox() {
overlay.style.display = 'none';
document.body.style.overflow = '';
}
window.openFullscreen = function (src) {
const foundIndex = photos.findIndex(p => src.includes(p.split('?')[0]));
currentIndex = foundIndex !== -1 ? foundIndex : 0;
showSlide(currentIndex);
overlay.style.display = 'flex';
document.body.style.overflow = 'hidden';
};
document.getElementById('lb-close').onclick = closeLightbox;
document.getElementById('lb-prev').onclick = function (e) { e.stopPropagation(); showSlide(currentIndex - 1); };
document.getElementById('lb-next').onclick = function (e) { e.stopPropagation(); showSlide(currentIndex + 1); };
overlay.onclick = function (e) {
if (e.target === overlay) closeLightbox();
};
document.addEventListener('keydown', function (e) {
if (overlay.style.display !== 'flex') return;
if (e.key === 'Escape') closeLightbox();
if (e.key === 'ArrowLeft') showSlide(currentIndex - 1);
if (e.key === 'ArrowRight') showSlide(currentIndex + 1);
});
let touchStartX = 0;
overlay.addEventListener('touchstart', function (e) {
touchStartX = e.changedTouches[0].screenX;
}, { passive: true });
overlay.addEventListener('touchend', function (e) {
const diff = e.changedTouches[0].screenX - touchStartX;
if (Math.abs(diff) > 40) {
if (diff > 0) showSlide(currentIndex - 1);
else showSlide(currentIndex + 1);
}
}, { passive: true });
})();
