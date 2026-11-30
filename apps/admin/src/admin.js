const field = id => document.getElementById(id);
let token = '';
let lessons = [];
let groupRequest = 0;
let scheduleRequest = 0;
const statusLine = field('status');
async function request(path, options = {}) {
  const headers = path.startsWith('/api/admin/') ? {Authorization: 'Bearer ' + token} : {};
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {...options, headers, cache: 'no-store'});
  const data = await response.json();
  if (!response.ok) throw Error(data.detail?.message || (typeof data.detail === 'string' ? data.detail : 'Ошибка запроса'));
  return data;
}
function options(id, items, label) {
  field(id).replaceChildren(...items.map(item => new Option(label(item), item.id)));
}
function invalidate() {
  scheduleRequest++;
  field('edit').hidden = true;
  statusLine.textContent = '';
}
async function groups() {
  invalidate();
  const sequence = ++groupRequest;
  field('group').replaceChildren();
  const data = await request('/api/v1/groups?course=' + field('course').value);
  if (sequence === groupRequest) options('group', data.items, item => item.name);
}
function showRoom() {
  const lesson = lessons.find(item => item.id === Number(field('lesson').value));
  field('current').textContent = 'Сейчас: ' + (lesson.classrooms || 'кабинет не указан');
  field('room').value = lesson.room_ids.length === 1 ? String(lesson.room_ids[0]) : '';
}
async function schedule() {
  invalidate();
  const sequence = scheduleRequest;
  const day = field('date').value;
  const params = new URLSearchParams({group_id:field('group').value, date_from:day, date_to:day});
  const data = await request('/api/v1/schedule?' + params);
  if (sequence !== scheduleRequest) return;
  lessons = data.days[0].lessons;
  options('lesson', lessons, item => item.lesson_number + ' пара · ' + item.subject + (item.subgroup ? ' · подгруппа ' + item.subgroup : '') + ' · ' + (item.teachers || 'без преподавателя'));
  if (!lessons.length) { statusLine.textContent = 'На этот день пар нет.'; return; }
  showRoom();
  field('edit').hidden = false;
}
function listen(id, event, action) {
  field(id).addEventListener(event, async e => {
    e.preventDefault();
    const button = e.submitter;
    if (button) button.disabled = true;
    try { await action(); } catch (error) { statusLine.textContent = error.message; }
    finally { if (button) button.disabled = false; }
  });
}
listen('login', 'submit', async () => {
  token = field('key').value;
  const rooms = await request('/api/admin/rooms');
  options('room', rooms.items, item => item.code);
  const courses = await request('/api/v1/courses');
  options('course', courses.items.map(item => ({id:item.course})), item => item.id);
  const today = new Date();
  field('date').value = new Date(today.getTime() - today.getTimezoneOffset()*60000).toISOString().slice(0,10);
  if (courses.items.length) await groups();
  field('key').value = '';
  field('login').hidden = true;
  field('lookup').hidden = false;
  statusLine.textContent = courses.items.length ? '' : 'Сначала импортируйте расписание.';
});
listen('course','change',groups);
listen('group','change',invalidate);
listen('date','change',invalidate);
listen('lookup','submit',schedule);
listen('lesson','change',showRoom);
listen('edit','submit',async () => {
  const lesson = lessons.find(item => item.id === Number(field('lesson').value));
  const roomId = Number(field('room').value);
  const result = await request('/api/admin/lessons/' + lesson.id + '/room', {
    method:'PUT', body:JSON.stringify({room_id:roomId, expected_rooms:lesson.room_ids})
  });
  lesson.room_ids = [roomId];
  lesson.classrooms = result.room;
  showRoom();
  statusLine.textContent = 'Сохранено. Кабинет ' + result.room + ' доступен в расписании.';
});
