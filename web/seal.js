// Encrypt for the private data repo. Same format as portfolio/vault.py:
//   {"v":1,"alg":"RSA-OAEP-256+A256GCM","z":0|1,"ek":…,"iv":…,"ct":…}
// A random AES-256-GCM key encrypts the data; the repo's RSA public key encrypts
// that AES key. The page only ever has the PUBLIC key, so it can encrypt but
// never decrypt.
"use strict";
(function (g) {
  const ALG = "RSA-OAEP-256+A256GCM";

  function b64(bytes) {
    bytes = new Uint8Array(bytes);
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000)
      s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  function unb64(s) {
    const bin = atob(s.replace(/\s+/g, ""));
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  async function gzip(bytes) {
    const stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream("gzip"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  async function sealForRepo(publicPem, obj) {
    const m = /-----BEGIN PUBLIC KEY-----([\s\S]+?)-----END PUBLIC KEY-----/.exec(publicPem);
    if (!m) throw new Error("public_key.pem is not a public key");
    const pub = await crypto.subtle.importKey("spki", unb64(m[1]),
      { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    let data = new TextEncoder().encode(JSON.stringify(obj));
    let z = 0;
    if (typeof CompressionStream !== "undefined") { data = await gzip(data); z = 1; }
    const raw = crypto.getRandomValues(new Uint8Array(32));
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const aes = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt"]);
    const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aes, data);
    const ek = await crypto.subtle.encrypt({ name: "RSA-OAEP" }, pub, raw);
    raw.fill(0);
    return JSON.stringify({ v: 1, alg: ALG, z, ek: b64(ek), iv: b64(iv), ct: b64(ct) });
  }

  g.Seal = { sealForRepo, b64, unb64 };
})(typeof window !== "undefined" ? window : globalThis);
