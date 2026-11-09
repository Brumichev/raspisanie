(() => {
  const tg = window.Telegram?.WebApp;
  tg?.ready();
  tg?.expand();

  const API_BASE = (window.IITE_API_BASE_URL || '').replace(/\/$/, '');
  const screen = document.querySelector('#screen');
  const groupDialog = document.querySelector('#groupDialog');
  const tabs = [...document.querySelectorAll('.tab')];
  const today = new Date();
  const dayNames = ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'];
  const monthNames = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

  let activeTab = 'schedule';
  let activeDay = today.getDay() === 0 ? 1 : today.getDay();
  let period = 'day';
  let selectedGroup = null;
  try { selectedGroup = JSON.parse(localStorage.getItem('iite-group') || 'null'); } catch {}
  if (!selectedGroup || !selectedGroup.id || !selectedGroup.name) selectedGroup = null;

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  }
  async function api(path) {
    let response;
    try {
      response = await fetch(API_BASE + path, {headers: {'Accept': 'application/json'}});
    } catch {
      throw new Error('Не удалось связаться с сервером. Проверь подключение и попробуй ещё раз.');
    }
    if (!response.ok) {
      let message = [502, 503, 504, 530].includes(response.status)
        ? `Сервер или туннель недоступен (HTTP ${response.status}).`
        : `Ошибка сервера (HTTP ${response.status}).`;
      try { message = (await response.json()).detail?.message || message; } catch {}
      throw new Error(message);
    }
    return response.json();
  }
  function dateLabel(date) {
    return `${dayNames[date.getDay()]}, ${date.getDate()} ${monthNames[date.getMonth()]}`;
  }
  function isoDate(date) {
    const offset = date.getTimezoneOffset();
    return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 10);
  }
  function startOfWeek(date) {
    const result = new Date(date);
    result.setDate(result.getDate() - ((result.getDay() + 6) % 7));
    result.setHours(0, 0, 0, 0);
    return result;
  }
  function dateForActiveDay() {
    const result = startOfWeek(today);
    result.setDate(result.getDate() + activeDay - 1);
    return result;
  }
  function roomLink(room) {
    const label = room ? escapeHtml(room) : 'Кабинет не указан';
    return `<button class="text-button room-link" data-room="${label}">${label} ↗</button>`;
  }
  function lessonCard(lesson) {
    const start = String(lesson.start_time || '').slice(0, 5);
    const end = String(lesson.end_time || '').slice(0, 5);
    const title = [lesson.subject, lesson.lesson_type].filter(Boolean).join(' · ');
    const teachers = lesson.teachers || 'Преподаватель не указан';
    const rooms = lesson.classrooms || 'Кабинет не указан';
    return `<article class="lesson"><div class="lesson-time">${escapeHtml(start)}<small>${escapeHtml(end)}</small></div><div class="lesson-rule"></div><div><h3 class="lesson-title">${escapeHtml(title)}</h3><div class="lesson-details"><span>${escapeHtml(teachers)}</span><span>·</span>${roomLink(rooms)}${lesson.subgroup ? `<span>· подгруппа ${escapeHtml(lesson.subgroup)}</span>` : ''}</div></div></article>`;
  }
  function groupCard() {
    const label = selectedGroup ? `${selectedGroup.course} курс · ${selectedGroup.name}` : 'Выбрать группу';
    return `<button class="group-card" id="chooseGroup"><span class="group-left"><span class="group-icon">${selectedGroup ? escapeHtml(selectedGroup.course) : '＋'}</span><span class="group-meta"><small>МОЯ ГРУППА</small><strong>${escapeHtml(label)}</strong></span></span><span class="chevron">›</span></button>`;
  }
  function setScheduleContent(container, data) {
    if (period === 'week') {
      const renderedDays = data.days.filter(day => day.lessons.length);
      if (!renderedDays.length) {
        container.innerHTML = '<div class="empty"><div class="empty-icon">✓</div><h3>Занятий нет</h3><p>За выбранную неделю в базе нет пар для этой группы.</p></div>';
        return;
      }
      container.innerHTML = renderedDays.map(day => {
        const d = new Date(`${day.date}T00:00:00`);
        return `<section class="week-day"><div class="section-head"><h2>${escapeHtml(dateLabel(d))}</h2><span class="week-badge">${day.academic_week ? `${day.academic_week} нед. · ${escapeHtml(day.week_type || '')}` : ''}</span></div><div class="lesson-list">${day.lessons.map(lessonCard).join('')}</div></section>`;
      }).join('');
    } else {
      const current = data.days.find(day => day.date === isoDate(dateForActiveDay()));
      if (!current || !current.lessons.length) {
        const outside = current && current.academic_week === null;
        container.innerHTML = `<div class="empty"><div class="empty-icon">${outside ? '◷' : '✓'}</div><h3>${outside ? 'Вне учебного периода' : 'Занятий нет'}</h3><p>${outside ? 'На эту дату учебная неделя в календаре не задана.' : 'В базе нет пар для этой группы на выбранный день.'}</p></div>`;
        return;
      }
      container.innerHTML = `<p class="week-badge day-week">${current.academic_week} неделя · ${escapeHtml(current.week_type || '')}</p><div class="lesson-list">${current.lessons.map(lessonCard).join('')}</div>`;
    }
    bindRoomLinks();
  }
  async function loadSchedule() {
    const container = document.querySelector('#scheduleContent');
    if (!container) return;
    if (!selectedGroup?.id) {
      container.innerHTML = '<div class="empty"><div class="empty-icon">▦</div><h3>Сначала выбери группу</h3><p>Список групп загрузится из базы расписания.</p></div>';
      return;
    }
    container.innerHTML = '<div class="empty"><div class="empty-icon">◌</div><h3>Загружаю расписание</h3><p>Получаю данные с сервера.</p></div>';
    const dayDate = dateForActiveDay();
    const from = period === 'week' ? startOfWeek(today) : dayDate;
    const to = period === 'week' ? new Date(startOfWeek(today).getTime() + 6 * 86400000) : dayDate;
    try {
      const query = new URLSearchParams({group_id: String(selectedGroup.id), date_from: isoDate(from), date_to: isoDate(to)});
      const data = await api(`/api/v1/schedule?${query}`);
      if (container.isConnected) setScheduleContent(container, data);
    } catch (error) {
      if (!container.isConnected) return;
      container.innerHTML = `<div class="empty"><div class="empty-icon">!</div><h3>Не удалось загрузить расписание</h3><p>${escapeHtml(error.message)}</p><button type="button" class="text-button" data-retry>Повторить</button></div>`;
      container.querySelector('[data-retry]').addEventListener('click', loadSchedule);
    }
  }
  function renderSchedule() {
    const weekStart = startOfWeek(today);
    const days = Array.from({length: 6}, (_, i) => { const d = new Date(weekStart); d.setDate(d.getDate() + i); return d; });
    screen.innerHTML = `<section class="hero"><p class="eyebrow">РАСПИСАНИЕ ИИТЭ</p><h1>${period === 'week' ? 'Эта неделя' : 'Привет!'}</h1><p class="hero-sub">${dateLabel(today)} · 2026/2027 учебный год</p></section>
      ${groupCard()}
      <div class="section-head"><h2>${period === 'week' ? 'Неделя' : 'Занятия'}</h2><div class="segmented"><button data-period="day" class="${period === 'day' ? 'active' : ''}">День</button><button data-period="week" class="${period === 'week' ? 'active' : ''}">Неделя</button></div></div>
      <div class="days">${days.map(d => `<button class="day ${d.getDay() === activeDay ? 'active' : ''}" data-day="${d.getDay()}"><span>${dayNames[d.getDay()]}</span><b>${d.getDate()}</b></button>`).join('')}</div>
      <div class="section-head"><h2>${dateLabel(dateForActiveDay())}</h2><button class="text-button" id="todayButton">Сегодня</button></div>
      <div id="scheduleContent"></div>`;
    document.querySelector('#chooseGroup').addEventListener('click', openGroupDialog);
    screen.querySelectorAll('[data-period]').forEach(button => button.addEventListener('click', () => { period = button.dataset.period; render(); }));
    screen.querySelectorAll('[data-day]').forEach(button => button.addEventListener('click', () => { activeDay = Number(button.dataset.day); render(); }));
    document.querySelector('#todayButton').addEventListener('click', () => { activeDay = today.getDay() || 1; render(); });
    loadSchedule();
  }
  async function renderMap(floorId = null, roomQuery = '') {
    screen.innerHTML = `<section class="hero"><p class="eyebrow">КОРПУС ИИТЭ</p><h1>Карта кабинетов</h1><p class="hero-sub">Найди кабинет или выбери этаж</p></section><div class="map-card"><div class="section-head" style="margin-top:0"><h2>Учебный корпус</h2><button class="text-button" id="findRoom">Поиск</button></div><div id="mapContent" class="empty"><div class="empty-icon">◌</div><h3>Загружаю карту</h3><p>Получаю кабинеты и этажи с сервера.</p></div></div>`;
    document.querySelector('#findRoom').addEventListener('click', async () => {
      const value = window.prompt('Номер кабинета');
      if (!value) return;
      const target = document.querySelector('#mapContent');
      target.innerHTML = '<div class="empty"><h3>Ищу кабинет</h3></div>';
      try {
        const result = await api(`/api/v1/rooms?query=${encodeURIComponent(value.trim())}`);
        if (!result.items.length) { target.innerHTML = '<div class="empty"><h3>Кабинет не найден</h3><p>Проверь номер или попробуй другой запрос.</p></div>'; return; }
        target.innerHTML = `<div class="room-results">${result.items.map(room => `<button class="room-result" data-floor="${room.floor_id || ''}"><b>${escapeHtml(room.code)}</b><span>${escapeHtml(room.building || 'Корпус не указан')} · ${room.floor == null ? 'этаж не указан' : `${room.floor} этаж`}</span></button>`).join('')}</div>`;
        target.querySelectorAll('[data-floor]').forEach(button => button.addEventListener('click', () => button.dataset.floor && renderMap(button.dataset.floor, value)));
      } catch (error) { target.innerHTML = `<div class="empty"><h3>Не удалось найти кабинет</h3><p>${escapeHtml(error.message)}</p></div>`; }
    });
    const target = document.querySelector('#mapContent');
    try {
      const result = await api('/api/v1/floors');
      if (!result.items.length) { target.innerHTML = '<div class="empty"><h3>Этажи ещё не добавлены</h3><p>Данные карты появятся после загрузки планов и кабинетов.</p></div>'; return; }
      if (roomQuery && !floorId) {
        const found = await api(`/api/v1/rooms?query=${encodeURIComponent(roomQuery)}`);
        floorId = found.items[0]?.floor_id || null;
      }
      const active = result.items.find(item => String(item.id) === String(floorId)) || result.items[0];
      const buttons = result.items.map(item => `<button class="floor-option ${item.id === active.id ? 'active' : ''}" data-floor="${item.id}">${escapeHtml(item.building)} · ${item.number} этаж</button>`).join('');
      target.innerHTML = `<div class="floor-switch">${buttons}</div><p class="map-legend">${active.plan_path ? 'План этажа загружен' : 'Изображение плана пока не добавлено'}</p><div id="floorRooms" class="room-results"><div class="empty"><h3>Загружаю кабинеты</h3></div></div>`;
      target.querySelectorAll('.floor-option').forEach(button => button.addEventListener('click', () => renderMap(button.dataset.floor, roomQuery)));
      const map = await api(`/api/v1/floors/${active.id}/map`);
      const rooms = map.rooms;
      const roomsNode = document.querySelector('#floorRooms');
      if (!rooms.length) roomsNode.innerHTML = '<div class="empty"><h3>Кабинетов на этаже пока нет</h3></div>';
      else roomsNode.innerHTML = `<div class="room-list">${rooms.map(room => `<div class="room-item ${roomQuery && room.code.toLowerCase().includes(roomQuery.toLowerCase()) ? 'room-highlight' : ''}"><b>${escapeHtml(room.code)}</b><span>${room.map_x == null || room.map_y == null ? 'Координаты не заданы' : `Метка ${escapeHtml(room.map_x)}, ${escapeHtml(room.map_y)}`}</span></div>`).join('')}</div>`;
    } catch (error) {
      target.innerHTML = `<div class="empty"><div class="empty-icon">!</div><h3>Не удалось загрузить карту</h3><p>${escapeHtml(error.message)} Проверь соединение с сервером.</p></div>`;
    }
  }
  function renderProfile() {
    const user = tg?.initDataUnsafe?.user;
    const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Студент ИИТЭ';
    const groupLabel = selectedGroup ? `${selectedGroup.course} курс · ${selectedGroup.name}` : 'Не выбрана';
    screen.innerHTML = `<section class="hero"><p class="eyebrow">ЛИЧНЫЙ РАЗДЕЛ</p><h1>Профиль</h1><p class="hero-sub">Настройки приложения</p></section>
      <div class="profile-card"><div class="profile-avatar">${escapeHtml(name.slice(0,1).toUpperCase())}</div><h2>${escapeHtml(name)}</h2><p>Профиль Telegram</p><div class="profile-row"><span>Моя группа</span><b>${escapeHtml(groupLabel)}</b></div><div class="profile-row"><span>Учебный год</span><b>2026/2027</b></div></div>
      <div class="section-head"><h2>Настройки</h2></div><button class="group-card" id="editGroup"><span class="group-left"><span class="group-icon">⚙</span><span class="group-meta"><small>РАСПИСАНИЕ</small><strong>Изменить группу</strong></span></span><span class="chevron">›</span></button>`;
    document.querySelector('#editGroup').addEventListener('click', openGroupDialog);
  }
  function bindRoomLinks() {
    screen.querySelectorAll('[data-room]').forEach(button => button.addEventListener('click', () => {
      activeTab = 'map';
      tabs.forEach(tab => tab.classList.toggle('active', tab.dataset.tab === activeTab));
      renderMap(null, button.dataset.room.split(',')[0].trim());
    }));
  }
  function render() {
    if (activeTab === 'schedule') renderSchedule();
    else if (activeTab === 'map') renderMap();
    else renderProfile();
  }
  function setTabs() {
    tabs.forEach(tab => tab.classList.toggle('active', tab.dataset.tab === activeTab));
    render();
  }
  async function openGroupDialog() {
    courseSelect.disabled = true;
    courseSelect.innerHTML = '<option value="">Выбери курс</option>';
    directionSelect.disabled = true;
    directionSelect.innerHTML = '<option>Сначала выбери курс</option>';
    groupSelect.disabled = true;
    groupSelect.innerHTML = '<option>Сначала выбери направление</option>';
    saveGroup.disabled = true;
    groupDialog.showModal();
    const state = document.querySelector('#groupLoadState');
    state.textContent = 'Загружаю курсы…';
    try {
      const result = await api('/api/v1/courses');
      state.textContent = result.items.length ? 'Выбери курс, направление и группу.' : 'В базе пока нет учебных групп.';
      courseSelect.innerHTML = '<option value="">Выбери курс</option>' + result.items.map(item => `<option value="${item.course}">${item.course} курс${Number(item.course) === 5 ? ' · специалитет' : ''}</option>`).join('');
      courseSelect.disabled = !result.items.length;
    } catch (error) {
      state.textContent = `${error.message} Проверь, запущен ли сервер.`;
    }
  }
  tabs.forEach(tab => tab.addEventListener('click', () => { activeTab = tab.dataset.tab; setTabs(); }));
  document.querySelector('#profileShortcut').addEventListener('click', () => { activeTab = 'profile'; setTabs(); });

  const courseSelect = document.querySelector('#courseSelect');
  const directionSelect = document.querySelector('#directionSelect');
  const groupSelect = document.querySelector('#groupSelect');
  const saveGroup = document.querySelector('#saveGroup');
  courseSelect.addEventListener('change', async () => {
    directionSelect.disabled = true; groupSelect.disabled = true; saveGroup.disabled = true;
    directionSelect.innerHTML = '<option>Загружаю направления…</option>';
    groupSelect.innerHTML = '<option>Сначала выбери направление</option>';
    if (!courseSelect.value) return;
    try {
      const result = await api(`/api/v1/directions?course=${courseSelect.value}`);
      directionSelect.innerHTML = '<option value="">Выбери направление</option>' + result.items.map(item => `<option value="${item.id}">${escapeHtml(item.name)} · ${escapeHtml(item.code)}</option>`).join('');
      directionSelect.disabled = !result.items.length;
      if (!result.items.length) directionSelect.innerHTML = '<option>Для этого курса направлений нет</option>';
    } catch (error) { document.querySelector('#groupLoadState').textContent = error.message; }
  });
  directionSelect.addEventListener('change', async () => {
    groupSelect.disabled = true; saveGroup.disabled = true;
    groupSelect.innerHTML = '<option>Загружаю группы…</option>';
    if (!directionSelect.value) return;
    try {
      const query = new URLSearchParams({course: courseSelect.value, direction_id: directionSelect.value});
      const result = await api(`/api/v1/groups?${query}`);
      groupSelect.innerHTML = '<option value="">Выбери группу</option>' + result.items.map(item => `<option value="${item.id}">${escapeHtml(item.name)}</option>`).join('');
      groupSelect.disabled = !result.items.length;
      if (!result.items.length) groupSelect.innerHTML = '<option>В этом направлении групп нет</option>';
    } catch (error) { document.querySelector('#groupLoadState').textContent = error.message; }
  });
  groupSelect.addEventListener('change', () => { saveGroup.disabled = !groupSelect.value; });
  saveGroup.addEventListener('click', async () => {
    const option = groupSelect.selectedOptions[0];
    if (!courseSelect.value || !directionSelect.value || !groupSelect.value || !option) return;
    selectedGroup = {id: Number(groupSelect.value), name: option.textContent, course: Number(courseSelect.value)};
    try { localStorage.setItem('iite-group', JSON.stringify(selectedGroup)); } catch {}
    groupDialog.close();
    render();
  });
  render();
})();
