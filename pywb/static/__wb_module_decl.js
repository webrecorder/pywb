// Exports the wombat proxies as module bindings for rewritten module scripts.
function localInit(name) {
  return (self._wb_wombat && self._wb_wombat.local_init && self._wb_wombat.local_init(name)) || self[name];
}

const wb_window = localInit("window");
const wb_globalThis = localInit("globalThis");
const wb_self = localInit("self");
const wb_document = localInit("document");
const wb_location = localInit("location");
const wb_top = localInit("top");
const wb_parent = localInit("parent");
const wb_frames = localInit("frames");
const wb_opener = localInit("opener");

export {
  wb_window as window,
  wb_globalThis as globalThis,
  wb_self as self,
  wb_document as document,
  wb_location as location,
  wb_top as top,
  wb_parent as parent,
  wb_frames as frames,
  wb_opener as opener,
};
