// Adapt only the BayCare preview. Fail the build if an upstream hook changes.
module.exports = function textEntry(source) {
  function edit(before, after) {
    if (source.split(before).length !== 2) throw Error('Unexpected home hook: ' + before);
    source = source.replace(before, () => after);
  }
  edit('  function composerPrompt() {', `  function onHome() {
    return !document.body.classList.contains('in-session');
  }
  function composerPrompt() {
    if (onHome()) return '';`);
  edit("    setHint(voice.prompt);", "    setHint(composerPrompt());");
  edit("  setHint(voice.prompt);\n  if(!legacy)", "  setHint(composerPrompt());\n  if(!legacy)");
  edit("setHint('已返回咨询。' + voice.prompt);", "setHint('已返回咨询。' + composerPrompt());");
  edit("    if(demo){label='发送';symbol='send';}", `    const home = onHome();
    const primary = byId('main-action');
    if (demo || (home && !modelRequest)) { label = '发送'; symbol = 'send'; }
    primary.disabled = home && !modelRequest && !draft.value.trim();
    primary.setAttribute('aria-describedby', home ? 'input-hint' : 'input-hint voice-mode');
    byId('voice-mode').hidden = home;
    if (home) byId('mic-rescue').hidden = true;`);
  for (const id of ['mic-check','voice-file','voice-replace','voice-cancel']) {
    const hook = "byId('" + id + "').hidden = ";
    edit(hook, hook + 'home || ');
  }
  edit('if(demo&&!draft.value.trim()&&!modelRequest)', 'if((demo || onHome()) && !draft.value.trim() && !modelRequest)');
  edit('function startCapture(kind) {\n    if (!canCompose())', 'function startCapture(kind) {\n    if (onHome() || !canCompose())');
  edit('if(canCompose())voice.start(kind)', 'if(!onHome() && canCompose())voice.start(kind)');
  edit('if (!canCompose()) return null;', 'if (onHome() || !canCompose()) return null;');
  // The tablet simulator inserts a fixed sample without requesting a microphone.
  edit('    const token = device.beginVoice();', `    if (onHome()) {
      draft.value = '我今天失眠了';
      draft.dispatchEvent(new Event('input'));
      draft.focus();
      return;
    }
    const token = device.beginVoice();`);
  return source;
};
