// Saves text the page already holds as a file. Nothing is requested from the server here.
export function downloadText(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type: type || "text/markdown" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
