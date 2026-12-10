class WabacReplay
{
  constructor(prefix, url, ts, staticPrefix, coll, swScopePrefix, injectScripts) {
    this.prefix = prefix;
    this.url = url;
    this.ts = ts;
    this.staticPrefix = staticPrefix;
    this.collName = coll;
    this.isRoot = coll === "$root";
    this.swScope = swScopePrefix;
    this.injectScripts = injectScripts;
    this.adblockUrl = undefined;
    this.lastInnerHash = window.location.hash;

    this.queryParams = {"replayPrefix": ""};
    if (this.isRoot) {
      this.queryParams["root"] = "$root";
    }
  }

  async init() {
    const scope = this.swScope + "/";

    await navigator.serviceWorker.register(
      `${this.staticPrefix}/sw.js?` + new URLSearchParams(this.queryParams).toString(),
      { scope },
    );

    let initedResolve = null;

    const inited = new Promise((resolve) => initedResolve = resolve);

    navigator.serviceWorker.addEventListener("message", (event) => {
      if (event.data.msg_type === "collAdded") {
        // the replay is ready to be loaded when this message is received
        initedResolve();
      }
    });

    const proxyPrefix = "";

    const msg = {
      msg_type: "addColl",
      name: this.collName,
      type: "live",
      root: this.isRoot,
      file: {"sourceUrl": `proxy:${proxyPrefix}`},
      skipExisting: true,
      extraConfig: {
        prefix: proxyPrefix,
        isLive: false,
        baseUrl: this.prefix,
        baseUrlAppendReplay: true,
        noPostToGet: false,
        archivePrefix: this.prefix,
        archiveMod: "ir_",
        proxyPassErrors: true,
        adblockUrl: this.adblockUrl,
        noPostToGet: true,
        injectScripts: this.injectScripts.map(src => "../" + src),
      },
    };

    if (!navigator.serviceWorker.controller) {
      navigator.serviceWorker.addEventListener("controllerchange", () => {
        navigator.serviceWorker.controller.postMessage(msg);
      });
    } else {
      navigator.serviceWorker.controller.postMessage(msg);
    }

    window.addEventListener("message", event => {
      let data = event.data;
      if (window.WBBanner) {
        window.WBBanner.onMessage(event);
      }
      if (data.wb_type === "load" || data.wb_type === "replace-url") {
        history.replaceState({}, data.title, this.prefix + data.ts + '/' + data.url);
      } else if (data.wb_type === "hashchange") {
        this.lastInnerHash = data.hash;
        if (window.location.hash !== data.hash) {
          window.location.hash = data.hash;
        }
      }
    });

    window.addEventListener("hashchange", () => {
      if (window.location.hash === this.lastInnerHash) {
        return;
      }
      const iframe = document.querySelector('#replay_iframe');
      const message = {wb_type: "outer_hashchange", hash: window.location.hash};
      iframe.contentWindow.postMessage(message, "*", undefined, true);
    });

    if (inited) {
      await inited;
    }

    this.load_url(this.url, this.ts);
  }

  // called by the Vue banner when the timeline is clicked
  load_url(url, ts) {
    const iframe = document.querySelector('#replay_iframe');
    iframe.src = `${this.prefix}${ts}mp_/${url}`;
  }
}
