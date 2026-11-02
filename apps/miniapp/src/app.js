(() => {
  const tg = window.Telegram?.WebApp;
  tg?.ready();
  tg?.expand();

  const screen = document.querySelector('#screen');
  const groupDialog = document.querySelector('#groupDialog');
  const tabs = [...document.querySelectorAll('.tab')];
  const today = new Date();
  const dayNames = ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'];
  const monthNames = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

  // Временные записи нужны только для показа интерфейса. Реальное расписание придёт из API.
  const demoLessons = [
    { time: '08:30', end: '10:00', title: 'Дискретная математика', type: 'Лекция', teacher: 'Пример преподавателя', room: 'Аудитория 204' },
    { time: '10:20', end: '11:50', title: 'Основы программирования', type: 'Практика', teacher: 'Пример преподавателя', room: 'Аудитория 318' },
    { time: '12:10', end: '13:40', title: 'Базы данных', type: 'Лабораторная', teacher: 'Пример преподавателя', room: 'Аудитория 412' }
  ];

  let activeTab = 'schedule';
  let activeDay = today.getDay() === 0 ? 1 : today.getDay();
  let period = 'day';
  let selectedCourse = '';
  let selectedGroup = '';
  const saved = localStorage.getItem('iite-group');
  if (saved) {
    try { ({ course: selectedCourse, group: selectedGroup } = JSON.parse(saved)); } catch {}
  }

  function dateLabel(date) {
    return `${dayNames[date.getDay()]}, ${date.getDate()} ${monthNames[date.getMonth()]}`;
  }
  function startOfWeek(date) {
    const result = new Date(date);
    const offset = (result.getDay() + 6) % 7;
    result.setDate(result.getDate() - offset);
    result.setHours(0, 0, 0, 0);
    return result;
  }
  function roomLink(room) {
    return `<button class="text-button room-link" data-room="${room}">${room} ↗</button>`;
  }
  function lessonCard(lesson) {
    return `<article class="lesson"><div class="lesson-time">${lesson.time}<small>${lesson.end}</small></div><div class="lesson-rule"></div><div><h3 class="lesson-title">${lesson.title}</h3><div class="lesson-details"><span>${lesson.type}</span><span>·</span><span>${lesson.teacher}</span><span>·</span>${roomLink(lesson.room)}</div></div></article>`;
  }
  function groupCard() {
    const label = selectedGroup ? `${selectedCourse} курс · ${selectedGroup}` : 'Группа не выбрана';
    return `<button class="group-card" id="chooseGroup"><span class="group-left"><span class="group-icon">${selectedGroup ? selectedCourse : '＋'}</span><span class="group-meta"><small>МОЯ ГРУППА</small><strong>${label}</strong></span></span><span class="chevron">›</span></button>`;
  }
  function renderSchedule() {
    const weekStart = startOfWeek(today);
    const days = Array.from({length: 6}, (_, i) => { const d = new Date(weekStart); d.setDate(d.getDate() + i); return d; });
    screen.innerHTML = `<section class="hero"><p class="eyebrow">РАСПИСАНИЕ ИИТЭ</p><h1>${period === 'week' ? 'Эта неделя' : 'Привет!'}</h1><p class="hero-sub">${dateLabel(today)} · 2026/2027 учебный год</p></section>
      ${groupCard()}<p class="demo-note"><i class="demo-dot"></i>Демонстрационные данные · подключение сервера впереди</p>
      <div class="section-head"><h2>${period === 'week' ? 'Неделя' : 'Занятия'}</h2><div class="segmented"><button data-period="day" class="${period === 'day' ? 'active' : ''}">День</button><button data-period="week" class="${period === 'week' ? 'active' : ''}">Неделя</button></div></div>
      <div class="days">${days.map((d, i) => `<button class="day ${d.getDay() === activeDay ? 'active' : ''}" data-day="${d.getDay()}"><span>${dayNames[d.getDay()]}</span><b>${d.getDate()}</b></button>`).join('')}</div>
      <div class="section-head"><h2>${dateLabel(days.find(d => d.getDay() === activeDay) || today)}</h2><button class="text-button" id="todayButton">Сегодня</button></div>
      <div class="lesson-list">${demoLessons.map(lessonCard).join('')}</div>`;
    document.querySelector('#chooseGroup').addEventListener('click', () => groupDialog.showModal());
    screen.querySelectorAll('[data-period]').forEach(button => button.addEventListener('click', () => { period = button.dataset.period; render(); }));
    screen.querySelectorAll('[data-day]').forEach(button => button.addEventListener('click', () => { activeDay = Number(button.dataset.day); render(); }));
    document.querySelector('#todayButton').addEventListener('click', () => { activeDay = today.getDay() || 1; render(); });
    bindRoomLinks();
  }
  function renderMap(room = '') {
    screen.innerHTML = `<section class="hero"><p class="eyebrow">КОРПУС ИИТЭ</p><h1>Карта кабинетов</h1><p class="hero-sub">Выбери этаж и найди нужную аудиторию</p></section>
      <div class="map-card"><div class="section-head" style="margin-top:0"><h2>Учебный корпус</h2><button class="text-button" id="findRoom">${room ? `№ ${room.replace(/\D/g,'') || '…'}` : 'Поиск'}</button></div>
      <div class="floor-switch"><button class="active">1 этаж</button><button>2 этаж</button><button>3 этаж</button></div>
      <div class="map-placeholder"><div class="floor-plan"><div class="map-room">Кабинет</div><div class="map-room hall">Коридор</div><div class="map-room">Кабинет</div><div class="map-room">Кабинет</div><div class="map-room">Кабинет</div><div class="map-room">Кабинет</div><span class="map-lock">⌖</span></div></div>
      <div class="map-legend"><i></i>${room ? `Отмечено место для ${room}` : 'План этажа появится после загрузки схемы'}</div></div>
      <p class="demo-note"><i class="demo-dot"></i>Схема и кабинеты пока демонстрационные</p>`;
    document.querySelector('#findRoom').addEventListener('click', () => {
      const value = window.prompt('Номер кабинета');
      if (value) renderMap(value.trim());
    });
    screen.querySelectorAll('.floor-switch button').forEach(button => button.addEventListener('click', () => {
      screen.querySelectorAll('.floor-switch button').forEach(item => item.classList.remove('active'));
      button.classList.add('active');
    }));
  }
  function renderProfile() {
    const user = tg?.initDataUnsafe?.user;
    const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Студент ИИТЭ';
    screen.innerHTML = `<section class="hero"><p class="eyebrow">ЛИЧНЫЙ РАЗДЕЛ</p><h1>Профиль</h1><p class="hero-sub">Настройки приложения</p></section>
      <div class="profile-card"><div class="profile-avatar">${name.slice(0,1).toUpperCase()}</div><h2>${name}</h2><p>Профиль Telegram</p><div class="profile-row"><span>Моя группа</span><b>${selectedGroup ? `${selectedCourse} курс · ${selectedGroup}` : 'Не выбрана'}</b></div><div class="profile-row"><span>Учебный год</span><b>2026/2027</b></div></div>
      <div class="section-head"><h2>Настройки</h2></div><button class="group-card" id="editGroup"><span class="group-left"><span class="group-icon">⚙</span><span class="group-meta"><small>РАСПИСАНИЕ</small><strong>Изменить группу</strong></span></span><span class="chevron">›</span></button>`;
    document.querySelector('#editGroup').addEventListener('click', () => groupDialog.showModal());
  }
  function bindRoomLinks() {
    screen.querySelectorAll('[data-room]').forEach(button => button.addEventListener('click', () => { activeTab = 'map'; setTabs(); renderMap(button.dataset.room); }));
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
  tabs.forEach(tab => tab.addEventListener('click', () => { activeTab = tab.dataset.tab; setTabs(); }));
  document.querySelector('#profileShortcut').addEventListener('click', () => { activeTab = 'profile'; setTabs(); });

  const courseSelect = document.querySelector('#courseSelect');
  const groupSelect = document.querySelector('#groupSelect');
  const saveGroup = document.querySelector('#saveGroup');
  courseSelect.addEventListener('change', () => {
    groupSelect.disabled = true;
    groupSelect.innerHTML = '<option>Группы будут загружены из API</option>';
    saveGroup.disabled = true;
  });
  saveGroup.addEventListener('click', () => {
    if (!courseSelect.value || !groupSelect.value) return;
    selectedCourse = courseSelect.value;
    selectedGroup = groupSelect.value;
    localStorage.setItem('iite-group', JSON.stringify({course: selectedCourse, group: selectedGroup}));
    groupDialog.close();
    render();
  });
  groupDialog.addEventListener('close', () => { courseSelect.value = selectedCourse; });
  render();
})();
