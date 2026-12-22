const nav = document.getElementById("nav");
const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 0);
window.addEventListener("scroll", onScroll, { passive: true });
onScroll();

// One open FAQ answer at a time, for browsers without <details name> support.
const faqs = document.querySelectorAll(".faq details");
faqs.forEach((item) => {
  item.addEventListener("toggle", () => {
    if (item.open) faqs.forEach((other) => other !== item && (other.open = false));
  });
});
