(() => {
  document.addEventListener("click", (event) => {
    const link = event.target?.closest?.("a[href]");
    if (!link) return;
    let url;
    try {
      url = new URL(link.href, location.href);
    } catch {
      return;
    }
    if (url.protocol !== "https:" && url.protocol !== "http:") return;
    const rel = (link.getAttribute("rel") || "").split(/\s+/);
    const goMatch = url.pathname.match(/(?:^|\/)go\/([a-z0-9-]+)\/?$/);
    const isExternal = url.origin !== location.origin;
    if (!isExternal && !goMatch && !rel.includes("sponsored")) return;
    const provider = goMatch
      ? goMatch[1]
      : url.hostname.replace(/^www\./, "");
    window.umami?.track("outbound-ref", {
      provider,
      repo: "referrals",
      path: location.pathname,
    });
  });
})();
