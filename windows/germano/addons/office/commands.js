/* Germano AI 2.00 — Ribbon ExecuteFunction per Word, Excel e PowerPoint. */
'use strict';

async function germanoQuickAnonymizeAll(event) {
  try {
    if (window.GermanoOfficeAddon && window.GermanoOfficeAddon.runQuickAll) {
      await window.GermanoOfficeAddon.runQuickAll();
    }
  } catch (e) {
    // errore silenziato verso Office; l'utente puo' aprire il taskpane per i dettagli
  } finally {
    if (event && typeof event.completed === 'function') event.completed();
  }
}

if (typeof Office !== 'undefined' && Office.actions && Office.actions.associate) {
  Office.onReady(() => {
    Office.actions.associate('germanoQuickAnonymizeAll', germanoQuickAnonymizeAll);
  });
}
window.germanoQuickAnonymizeAll = germanoQuickAnonymizeAll;
