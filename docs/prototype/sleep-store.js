/* Confirmed records only. Static hosting uses IndexedDB; FastAPI uses a private browser profile. */
window.BedsideSleepStore = (() => {
  let dbPromise;
  function openDatabase() {
    if (!dbPromise) {
      dbPromise = new Promise((resolve, reject) => {
        const request = indexedDB.open('bedside-sleep-trial', 1);
        request.onupgradeneeded = () => {
          request.result.createObjectStore('records', {keyPath:'id'});
          request.result.createObjectStore('settings');
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      }).catch(error => { dbPromise = null; throw error; });
    }
    return dbPromise;
  }

  async function access(name, mode, operation) {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(name, mode);
      let result, problem;
      tx.oncomplete = () => resolve(result);
      tx.onabort = () => reject(problem || tx.error || new Error('浏览器存储不可用。'));
      operation(tx.objectStore(name), value => { result = value; }, message => {
        problem = new Error(message); tx.abort();
      });
    });
  }

  const toHex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  function newId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    const hex = toHex(bytes);
    return [hex.slice(0,8), hex.slice(8,12), hex.slice(12,16), hex.slice(16,20), hex.slice(20)].join('-');
  }

  function profile(create) {
    return access('settings', create ? 'readwrite' : 'readonly', (store, done) => {
      const found = store.get('profile');
      found.onsuccess = () => {
        let key = found.result;
        if (!key && create) {
          key = toHex(crypto.getRandomValues(new Uint8Array(32)));
          store.put(key, 'profile');
        }
        done(key);
      };
    });
  }

  function usesApi() {
    if (window.BedsideSleepApi === undefined) throw new Error('存储配置未加载，请刷新后重试。');
    return Boolean(window.BedsideSleepApi);
  }

  async function request(key, method, suffix = '', body) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 9000);
    try {
      const headers = {'X-Bedside-Profile':key};
      if (body) headers['Content-Type'] = 'application/json';
      const response = await fetch(window.BedsideSleepApi + suffix, {method, headers, cache:'no-store',
        body:body ? JSON.stringify(body) : undefined, signal:controller.signal});
      if (response.status === 204) return;
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '试用服务未能处理这条记录。');
      return data;
    } finally { clearTimeout(timer); }
  }

  async function list() {
    if (usesApi()) {
      const key = await profile(false);
      return key ? request(key, 'GET') : [];
    }
    const rows = await access('records','readonly',(store, done) => {
      const read = store.getAll(); read.onsuccess = () => done(read.result);
    });
    return rows.sort((a, b) => b.created_at.localeCompare(a.created_at) || b.id.localeCompare(a.id));
  }

  async function summary() {
    if (usesApi()) {
      const key = await profile(false);
      return key ? request(key, 'GET', '/summary') : {total:0, pending:0};
    }
    const rows = await list();
    return {total:rows.length, pending:rows.filter(row => row.follow_up && !row.outcome).length};
  }

  async function confirm(id, fields) {
    if (usesApi()) return request(await profile(true), 'PUT', '/' + id, {confirmed:true, ...fields});
    return access('records','readwrite',(store, done, fail) => {
      const read = store.get(id);
      read.onsuccess = () => {
        if (read.result) {
          if (Object.keys(fields).some(key => fields[key] !== read.result[key])) return fail('这条记录已按先前确认的内容保存。');
          done(read.result); return;
        }
        const record = {id, ...fields, created_at:new Date().toISOString(), outcome:null, action_result:null, feedback_at:null};
        store.add(record); done(record);
      };
    });
  }

  async function feedback(id, outcome, actionResult) {
    const fields = {outcome, action_result:actionResult};
    if (usesApi()) return request(await profile(false), 'PUT', '/' + id + '/feedback', fields);
    return access('records','readwrite',(store, done, fail) => {
      const read = store.get(id);
      read.onsuccess = () => {
        const record = read.result;
        if (!record) return fail('这条记录已删除。');
        if (!record.follow_up || (record.action === 'wake_time') !== Boolean(actionResult)) return fail('请核对这条记录约定的回访项目。');
        if (record.outcome) {
          if (record.outcome !== outcome || record.action_result !== actionResult) return fail('这条回访已经保存，请重新打开查看。');
          done(record); return;
        }
        Object.assign(record, fields, {feedback_at:new Date().toISOString()});
        store.put(record); done(record);
      };
    });
  }

  async function remove(id) {
    if (usesApi()) return request(await profile(false), 'DELETE', '/' + id);
    return access('records','readwrite',store => store.delete(id));
  }

  return {newId, list, summary, confirm, feedback, remove};
})();
