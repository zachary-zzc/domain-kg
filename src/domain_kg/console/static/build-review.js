const textType = type => type?.startsWith("text/") || type === "application/json";

export function inlineSource(text) {
  return {bytes: new TextEncoder().encode(text).length, mediaType: "text/plain"};
}

export function estimateBuild(sources) {
  const input = {low: 0, high: 0}, output = {low: 0, high: 0};
  let count = 0, unknown = 0, uncertain = false;
  for (const {bytes, mediaType} of sources) {
    if (!Number.isSafeInteger(bytes) || bytes < 0) { unknown++; continue; }
    if (bytes === 0) continue;
    count++;
    const plain = textType(mediaType), image = mediaType?.startsWith("image/");
    uncertain ||= !plain;
    // Text uses a UTF-8 byte range. Containers and scanned pages need a wider
    // guess until the parser can distinguish text, compression, and images.
    const sourceTokensLow = image ? 64 : Math.ceil(bytes / (plain ? 5 : 40));
    const sourceTokensHigh = image ? 2048 : Math.ceil(bytes / (plain ? 2 : 1));
    const chunksLow = Math.ceil(sourceTokensLow / 1400), chunksHigh = Math.ceil(sourceTokensHigh / 600);
    // Each window adds extraction instructions, embeddings of text/facts,
    // and a model-generated response. The high end includes room for retries.
    input.low += 2 * sourceTokensLow + 500 * chunksLow;
    input.high += 4 * sourceTokensHigh + 2000 * chunksHigh + (image ? 4096 : 0);
    output.low += Math.max(96 * chunksLow, Math.ceil(sourceTokensLow / 4));
    output.high += Math.max(512 * chunksHigh, sourceTokensHigh);
  }
  return {
    input, output, sources: count, unknown, uncertain,
    total: {low: input.low + output.low, high: input.high + output.high},
  };
}

export function formatBuildEstimate(range, locale) {
  const number = new Intl.NumberFormat(locale);
  return `${number.format(range.low)}–${number.format(range.high)}`;
}

export function showBuildEstimate(container, estimate, locale = "en") {
  for (const name of ["input", "output", "total"]) {
    container.querySelector(`[data-estimate-${name}]`).textContent =
      estimate.sources ? formatBuildEstimate(estimate[name], locale) : "—";
  }
  container.querySelector("[data-estimate-uncertain]").hidden = !estimate.uncertain;
  container.querySelector("[data-estimate-unknown]").hidden = !estimate.unknown;
}

export function confirmBuild(sources) {
  const dialog = document.querySelector("[data-build-review]");
  if (!dialog || dialog.open || !sources.length) return Promise.resolve(false);
  showBuildEstimate(dialog, estimateBuild(sources), document.documentElement.lang || "en");
  return new Promise(resolve => {
    dialog.returnValue = "";
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "build"), {once: true});
    dialog.showModal();
  });
}
