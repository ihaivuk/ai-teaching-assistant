/**
 * Form settings the Google Forms API cannot set (scripts/gforms.py).
 *
 * Lives in the teacher's own Apps Script project, linked to the same Google Cloud project as the
 * OAuth client of gforms.py and deployed as an API executable ("Only myself"). gforms.py calls it
 * through the Apps Script API (scripts.run, devMode) with the teacher's sign-in, so the latest saved
 * code runs. After a change here, paste this file into the project again and save; gforms.py
 * compares VERSION with this file and says when the project is behind.
 */
var VERSION = 2;

/**
 * Shuffle the question order, no editing after submit, no link to answer again; students open the form
 * without a Google account: no e-mail collected, no one-response limit (it needs a sign-in). Returns the result.
 */
function applyFormSettings(formId) {
  var form = FormApp.openById(formId);
  form.setShuffleQuestions(true);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  form.setCollectEmail(false);
  form.setLimitOneResponsePerUser(false);
  return readFormSettings(formId);
}

/** The settings as they are now, for checking after a change. */
function readFormSettings(formId) {
  var form = FormApp.openById(formId);
  return {
    version: VERSION,
    isQuiz: form.isQuiz(),
    shuffleQuestions: form.getShuffleQuestions(),
    allowResponseEdits: form.canEditResponse(),
    respondAgainLink: form.hasRespondAgainLink(),
    collectsEmail: form.collectsEmail(),
    limitOneResponse: form.hasLimitOneResponsePerUser()
  };
}
