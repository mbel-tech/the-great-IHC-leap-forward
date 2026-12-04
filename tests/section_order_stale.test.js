// The stale half of section_order_stored.test.js, in its own process because the
// page reads its store once, on load.
process.env.LS_STALE = "1";
require("./section_order_stored.test.js");
