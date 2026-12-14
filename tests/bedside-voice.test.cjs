const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = readFileSync(path.join(__dirname, '../docs/prototype/voice-input.js'), 'utf8');

function setup({mic, browser = false, secure = true, fetch} = {}) {
  const out = {messages:[], hints:[], requests:0, recorded:0, stopped:0};
  const window = {
    BedsideVoiceApi:browser ? null : '/api/voice/transcribe', isSecureContext:secure,
    SpeechRecognition:class {
      start() { out.recognition = this; this.onstart(); }
      abort() {}
    },
    MediaRecorder:class {
      start() { out.recorded++; this.state = 'recording'; }
      stop() {
        this.state = 'inactive';
        this.ondataavailable({data:'audio'});
        queueMicrotask(() => this.onstop());
      }
    }
  };
  const track = {stop() { out.stopped++; }};
  const getUserMedia = mic || (async () => ({getTracks:() => [track], getAudioTracks:() => [track]}));
  const context = {
    window, navigator:{mediaDevices:{getUserMedia}}, Blob, AbortController, setTimeout, clearTimeout, clearInterval,
    fetch:(url, options) => {
      out.requests++;
      assert.equal(url, '/api/voice/transcribe');
      assert.ok(options.body instanceof Blob);
      out.signal = options.signal;
      return fetch ? fetch() : Response.json({text:'我今天失眠了'});
    }
  };
  vm.runInNewContext(source, context);
  out.voice = window.createBedsideVoice({
    hint:text => out.hints.push(text), changed() {}, level:{}, submit:text => out.messages.push(text)
  });
  return out;
}

const next = () => new Promise(resolve => setImmediate(resolve));

test('stopping one recording releases the track and posts a single final question', async () => {
  const s = setup();
  s.voice.start();
  await next();
  assert.equal(s.voice.phase, 'listening');
  s.voice.finish();
  await next();
  assert.equal(s.stopped, 1);
  assert.equal(s.requests, 1);
  assert.deepEqual(s.messages, ['我今天失眠了']);
  assert.equal(s.voice.phase, undefined);
});

test('a cancelled turn cannot submit its late transcription', async () => {
  let resolve;
  const deferred = new Promise(done => { resolve = done; });
  const s = setup({fetch:() => deferred});
  s.voice.start();
  await next();
  s.voice.finish();
  await next();
  s.voice.cancel();
  assert.equal(s.signal.aborted, true);
  resolve(Response.json({text:'迟到的回答'}));
  await next();
  assert.deepEqual(s.messages, []);
});

test('checking, cancelling and rejecting permission never record or submit', async () => {
  const check = setup();
  check.voice.start('check');
  await next();
  check.voice.finish();
  assert.equal(check.stopped, 1);
  const turn = setup();
  turn.voice.start();
  turn.voice.cancel();
  await next();
  assert.equal(turn.stopped, 1);
  const denied = setup({mic:async () => { throw new DOMException('denied', 'NotAllowedError'); }});
  denied.voice.start();
  await next();
  assert.match(denied.hints.at(-1), /麦克风权限/);
  for (const s of [check, turn, denied]) {
    assert.equal(s.voice.phase, undefined);
    assert.equal(s.recorded, 0);
    assert.equal(s.requests, 0);
    assert.deepEqual(s.messages, []);
  }
});

test('LAN HTTP uses the system recorder even if a speech global exists', () => {
  const s = setup({secure:false});
  assert.equal(s.voice.mode, 'file');
  assert.equal(s.voice.canCheck, false);
  assert.equal(s.voice.canPick, true);
});

test('browser fallback submits a final result once and never sends interim text', () => {
  const s = setup({browser:true});
  s.voice.start();
  const heard = isFinal => s.recognition.onresult({results:[{isFinal, 0:{transcript:'我今天失眠了'}}]});
  heard(false);
  assert.deepEqual(s.messages, []);
  heard(true);
  heard(true);
  s.recognition.onend();
  assert.deepEqual(s.messages, ['我今天失眠了']);
  assert.equal(s.requests, 0);
});
