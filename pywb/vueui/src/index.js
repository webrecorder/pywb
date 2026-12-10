import appData from "./App.vue";

import { PywbData } from "./model.js";
import { PywbI18N } from "./i18n.js";

import { createApp } from "vue";
import { injectCSS } from "virtual:css-injected-by-js";


// ===========================================================================
export function main(config, locale, i18nStrings) {
  // add component styles now rather than when vueui.js loads, so that they
  // come after the page's own stylesheets (e.g. bootstrap), as with Vue 2
  injectCSS();
  PywbI18N.init(locale, i18nStrings);
  new CDXLoader(config);
}

// ===========================================================================
class CDXLoader {
  constructor(config) {
    this.loadingSpinner = null;
    this.loaded = false;
    this.opts = {};
    this.url = config.url;
    this.prefix = config.prefix;
    this.staticPrefix = config.staticPrefix;
    this.logoUrl = config.logoUrl;
    this.logoHomeUrl = config.logoHomeUrl;
    this.navbarBackground = config.navbarBackground;
    this.navbarColor = config.navbarColor;
    this.navbarLightButtons = config.navbarLightButtons;
    this.disablePrinting = config.disablePrinting;

    this.timestamp = config.timestamp;

    this.isReplay = (config.timestamp !== undefined);

    setTimeout(() => {
      if (!this.loaded) {
        this.loadingSpinner = new LoadingSpinner({text: PywbI18N.instance?.getText('Loading...'), isSmall: !!this.timestamp}); // bootstrap loading-spinner EARLY ON
        this.loadingSpinner.setOn();
      }
    }, 500);

    if (this.isReplay) {
      window.WBBanner = new VueBannerWrapper(this, this.url, this.timestamp);
    }

    let queryURL;
    let url;

    // query form *?=url...
    if (window.location.href.indexOf("*?") > 0) {
      queryURL = window.location.href.replace("*?", "cdx?") + "&output=json";
      url = new URL(queryURL).searchParams.get("url");

    // otherwise, traditional calendar form /*/<url>
    } else if (this.url) {
      url = this.url
      const params = new URLSearchParams();
      params.set("url", url);
      params.set("output", "json");
      queryURL = this.prefix + "cdx?" + params.toString();

    // otherwise, an error since no URL
    } else {
      throw new Error("No query URL specified");
    }

    const hashIndex = url.indexOf("#");
    this.urlHash = hashIndex >= 0 ? url.substring(hashIndex) : "";

    config.logoImg = this.staticPrefix + "/" + (!!this.logoUrl ? this.logoUrl : "pywb-logo-sm.png");

    this.app = this.initApp(config);

    this.loadCDX(queryURL).then((cdxList) => {
      this.setAppData(cdxList, url, config.timestamp);
    });
  }

  initApp(config = {}) {
    const app = createApp(appData, {
      onShowSnapshot: (snapshot) => this.loadSnapshot(snapshot),
      onDataSetAndRenderCompleted: () => {
        if (this.loadingSpinner) {
          this.loadingSpinner.setOff(); // only turn off loading-spinner AFTER app has told us it is DONE DONE
        }
        this.loaded = true;
      }
    });

    app.config.globalProperties.$_ = (id, embeddedVariableStrings=null) => PywbI18N.instance.getText(id, embeddedVariableStrings);

    // Vue 3 mounts inside the container rather than replacing it as Vue 2
    // did, so swap the placeholder (which may have a fixed height) for the app
    const container = document.querySelector("#app");
    const vm = app.mount(container);
    container.replaceWith(vm.$el);

    vm.config = {...vm.config, ...config, prefix: this.prefix};

    return vm;
  }

  async updateSnapshot(url, timestamp) {
    const params = new URLSearchParams();
    params.set("url", url);
    params.set("output", "json");
    const queryURL = this.prefix + "cdx?" + params.toString();

    const cdxList = await this.loadCDX(queryURL);

    this.setAppData(cdxList, url, timestamp);
  }

  async updateTimestamp(url, timestamp) {
    this.timestamp = timestamp;

    if (this.cdxLoading) {
      return;
    }

    this.app.setSnapshot({url, timestamp});
  }

  setAppData(cdxList, url, timestamp) {
    this.app.setData(new PywbData(cdxList));

    this.app.initBannerState(this.isReplay);

    // if set on initial load, may not have timestamp yet
    // will be updated later
    if (timestamp) {
      this.updateTimestamp(url, timestamp);
    }
  }

  async loadCDX(queryURL) {
    //  this.loadingSpinner.setOn(); // start loading-spinner when CDX loading begins
    this.cdxLoading = true;
    const queryWorker = new Worker(this.staticPrefix + "/queryWorker.js");

    const p = new Promise((resolve) => {
      const cdxList = [];

      queryWorker.addEventListener("message", (event) => {
        const data = event.data;
        switch (data.type) {
        case "cdxRecord":
          cdxList.push(data.record);
          break;

        case "finished":
          this.cdxLoading = false;
          resolve(cdxList);
          break;
        }
      });
    });

    queryWorker.postMessage({
      type: "query",
      queryURL
    });

    const results = await p;

    queryWorker.terminate();
    //delete queryWorker;

    return results;
  }

  loadSnapshot(snapshot, reloadIFrame=true) {
    if (!this.isReplay) {
      const hash = snapshot.url.includes("#") ? "" : (this.urlHash || window.location.hash);
      window.location.href = this.prefix + snapshot.id + "/" + snapshot.url + hash;
    } else if (window.cframe) {
      const ts = snapshot.id + "";
      if (ts !== this.timestamp) {
        window.cframe.load_url(snapshot.url, ts, reloadIFrame);
      }
    }
  }
}


// ===========================================================================
class VueBannerWrapper
{
  constructor(loader, url, ts) {
    this.loading = true;
    this.lastSurt = this.getSurt(url);
    this.lastTs = ts;
    this.loader = loader;
  }

  init() {}

  stillIndicatesLoading() {
    return this.loading;
  }

  updateCaptureInfo(/*url, ts, is_live*/) {
    this.loading = false;
  }

  onMessage(event) {
    const type = event.data.wb_type;

    if (type === "load" || type === "replace-url") {
      const surt = this.getSurt(event.data.url);

      if (event.data.title) {
        this.loader.app.updateTitle(event.data.title);
      }

      if (surt !== this.lastSurt) {
        this.loader.updateSnapshot(event.data.url, event.data.ts);
        this.lastSurt = surt;
      } else if (event.data.ts !== this.lastTs) {
        this.loader.updateTimestamp(event.data.url, event.data.ts);
        this.lastTs = event.data.ts;
      }
    }
  }

  getSurt(url) {
    try {
      if (!url.startsWith("https:") && !url.startsWith("http:")) {
        return url;
      }
      url = url.replace(/^(https?:\/\/)www\d*\./, "$1");
      const urlObj = new URL(url.toLowerCase());

      const hostParts = urlObj.hostname.split(".").reverse();
      let surt = hostParts.join(",");
      if (urlObj.port) {
        surt += ":" + urlObj.port;
      }
      surt += ")";
      surt += urlObj.pathname;
      if (urlObj.search) {
        urlObj.searchParams.sort();
        surt += urlObj.search;
      }
      return surt;
    } catch (e) {
      return url;
    }
  }
}
