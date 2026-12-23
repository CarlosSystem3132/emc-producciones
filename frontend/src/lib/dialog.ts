/** Confirmaciones del panel con `<dialog>` nativo (foco y Escape incluidos). */
function open(message: string, withInput: boolean): Promise<string | null> {
  const dialog = document.createElement('dialog');
  dialog.className = 'panel-dialog';
  dialog.innerHTML = `<form method="dialog"><p></p>${withInput ? '<input type="text" aria-label="Motivo">' : ''}<div><button value="no">Volver</button><button value="ok">Aceptar</button></div></form>`;
  dialog.querySelector('p')!.textContent = message;
  document.body.append(dialog);
  dialog.showModal();
  return new Promise((resolve) => dialog.addEventListener('close', () => {
    const value = dialog.querySelector('input')?.value ?? '';
    dialog.remove();
    resolve(dialog.returnValue === 'ok' ? value : null);
  }, { once: true }));
}
export const askConfirm = async (message: string) => (await open(message, false)) !== null;
export const askText = (message: string) => open(message, true);
