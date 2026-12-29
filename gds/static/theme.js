// Applies the stored theme before the console draws, so a light-theme user does not see a dark flash.
(function () {
  "use strict";
  var theme = localStorage.getItem("gds-theme-v2");
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else if (theme === "light") document.documentElement.setAttribute("data-theme", "light");
})();
