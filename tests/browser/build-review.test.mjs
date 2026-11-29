import assert from "node:assert/strict";
import test from "node:test";
import {estimateBuild, formatBuildEstimate, inlineSource} from "../../src/domain_kg/console/static/build-review.js";

test("constructing from pasted text includes extraction and embedding input and model output", () => {
  const quote = estimateBuild([inlineSource("文档 A")]);
  assert.equal(quote.sources, 1);
  assert.equal(quote.uncertain, false);
  assert.ok(quote.input.low > 6);
  assert.ok(quote.output.low > 0);
  assert.equal(quote.total.high, quote.input.high + quote.output.high);
});

test("an import adds only its selected sources and flags compressed documents and images", () => {
  const text = {bytes: 12000, mediaType: "text/markdown"};
  const pdf = {bytes: 12000, mediaType: "application/pdf"};
  const image = {bytes: 12000, mediaType: "image/png"};
  const single = estimateBuild([text]);
  const mixed = estimateBuild([text, pdf, image, {bytes: 0, mediaType: "text/plain"}]);
  assert.equal(mixed.sources, 3);
  assert.equal(mixed.uncertain, true);
  assert.ok(mixed.total.low > single.total.low);
  assert.ok(mixed.total.high > mixed.total.low);
  assert.match(formatBuildEstimate(mixed.total, "en"), /^[\d,]+–[\d,]+$/);
});
