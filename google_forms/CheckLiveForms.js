/**
 * ============================================================
 * KrishiMitra AI
 * CheckLiveForms.js
 *
 * Read-only check: does each live form (the newest copy of each
 * kind) still ask the questions in definitions/*?
 *
 * The backend import matches CSV columns to these definitions by
 * question title, so any difference here means that form's
 * responses can't be imported.
 *
 * Usage (Apps Script editor): run checkLiveForms(). Changes nothing.
 * ============================================================
 */

function checkLiveForms() {

  const definitions = {
    registration: FARMER_QUESTIONS,
    weekly:       WEEKLY_QUESTIONS,
    harvest:      HARVEST_QUESTIONS
  };
  const forms = findKrishiMitraForms();

  Object.keys(definitions).forEach(function (kind) {

    Logger.log("");
    const form = newestFormOfKind_(forms, kind);
    if (!form) {
      Logger.log("==== %s: no live form found", kind);
      return;
    }

    const diff = compareWithDefinition_(form, definitions[kind]);
    const missing = diff.missing, extra = diff.extra;

    Logger.log("==== %s: %s", kind, missing.length || extra.length ? "DIFFERENT from definitions" : "matches definitions ✔");
    Logger.log("   created %s · %s questions live · %s in definitions · %s responses",
      getCreatedDate_(form), String(diff.live), String(diff.expected), String(form.getResponses().length));
    Logger.log("   SHARE link: %s", getShareLink_(form));

    if (missing.length) {
      Logger.log("   In definitions, NOT in the live form (%s):", String(missing.length));
      missing.forEach(function (t) { Logger.log("     - %s", oneLine_(t)); });
    }
    if (extra.length) {
      Logger.log("   In the live form, NOT in definitions (%s):", String(extra.length));
      extra.forEach(function (t) { Logger.log("     + %s", oneLine_(t)); });
    }

  });

}


/**
 * Question titles in `questions` (a definitions/* array) missing from the
 * live form, and live question titles not in `questions`.
 * Returns { missing: [...], extra: [...], live: n, expected: n }.
 */
function compareWithDefinition_(form, questions) {

  const layout = [FormApp.ItemType.PAGE_BREAK, FormApp.ItemType.SECTION_HEADER];
  const live = form.getItems()
    .filter(function (item) { return layout.indexOf(item.getType()) === -1; })
    .map(function (item) { return item.getTitle(); });
  const expected = questions
    .filter(function (q) { return q.type !== "section"; })
    .map(function (q) { return q.title; });

  const liveKeys = live.map(titleKey_);
  const expectedKeys = expected.map(titleKey_);
  return {
    missing: expected.filter(function (t) { return liveKeys.indexOf(titleKey_(t)) === -1; }),
    extra: live.filter(function (t) { return expectedKeys.indexOf(titleKey_(t)) === -1; }),
    live: live.length,
    expected: expected.length
  };

}


function oneLine_(title) {

  return String(title).replace(/\s+/g, " ");

}
