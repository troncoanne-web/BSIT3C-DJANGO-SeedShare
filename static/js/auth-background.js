(function () {
  const background = document.querySelector('[data-auth-backgrounds]');
  if (!background) return;

  const images = background.dataset.authBackgrounds.split('|').filter(Boolean);
  const slides = Array.from(background.querySelectorAll('.auth-background__slide'));
  if (!images.length || slides.length !== 2) return;

  images.forEach((src) => {
    const image = new Image();
    image.src = src;
  });

  let currentImage = 0;
  let visibleSlide = 0;
  slides[visibleSlide].style.backgroundImage = `url("${images[currentImage]}")`;

  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || images.length < 2) {
    return;
  }

  window.setInterval(() => {
    currentImage = (currentImage + 1) % images.length;
    const nextSlide = 1 - visibleSlide;
    slides[nextSlide].style.backgroundImage = `url("${images[currentImage]}")`;
    slides[nextSlide].classList.add('is-visible');
    slides[visibleSlide].classList.remove('is-visible');
    visibleSlide = nextSlide;
  }, 4000);
})();
