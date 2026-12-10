const $=s=>document.querySelector(s);
window.Telegram?.WebApp?.ready();
window.Telegram?.WebApp?.expand();

let weeks=[], catalog=[], groupsByName=new Map();
let displayedRows=[], scheduleRequest=0;
const apiBase=(window.IITE_API_BASE_URL||'').replace(/\/$/,'');
async function api(path){
 const response=await fetch(apiBase+'/api/v1/'+path,{headers:{Accept:'application/json'},cache:'no-store'});
 if(!response.ok)throw new Error('HTTP '+response.status);
 return response.json();
}
const names=['Понедельник','Вторник','Среда','Четверг','Пятница','Суббота','Воскресенье'];
const universityDate=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'});
const dateLabel=new Intl.DateTimeFormat('ru-RU',{timeZone:'UTC',day:'numeric',month:'long'});
const dayMs=86400000;
function currentWeek(){
 const today=universityDate.format(new Date());
 return weeks.findIndex(({date_from:start,date_to:end})=>today>=start&&today<=end);
}
function monday(index){
 const date=new Date(weeks[index].date_from);
 return +date-((date.getUTCDay()+6)%7)*dayMs;
}
function todayIndex(index){
 return (Date.parse(universityDate.format(new Date()))-monday(index))/dayMs;
}
let week=0, day=0, weekly=false, dates=[];
function escapeText(value){return String(value??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
const rooms=[["113-2", "Аудитория", "", 0, null], ["114б-2", "Аудитория", "", 0, null], ["118-2", "Аудитория", "", 0, null], ["128-2", "Читальный зал", "библиотека книги", 5, "https://www.vlsu.ru/sveden/objects"], ["129-2", "Электронный читальный зал", "библиотека книги", 0, "https://www.vlsu.ru/sveden/objects"], ["213-2", "Мультимедийная аудитория", "ИАиК", 0, "https://gi.vlsu.ru/index.php?id=63"], ["216а-2", "Мультимедийная аудитория", "ИАиК", 0, "https://gi.vlsu.ru/index.php?id=63"], ["216б-2", "Аудитория", "", 0, null], ["217-2", "Компьютерный класс", "компьютеры ПК ИАиК", 4, "https://gi.vlsu.ru/index.php?id=63"], ["218-2", "Учебно-методический кабинет кафедры МиИК", "преподавательская кафедра", 0, "https://gi.vlsu.ru/index.php?id=62"], ["224-2", "Учебная аудитория", "МиИК", 0, "https://gi.vlsu.ru/index.php?id=62"], ["225-2", "Учебная аудитория", "ИАиК", 0, "https://gi.vlsu.ru/index.php?id=63"], ["302б-2", "Аудитория", "", 0, null], ["305а-2", "Аудитория", "", 0, null], ["306-2", "Аудитория", "", 0, null], ["311-2", "Аудитория", "", 0, null], ["317-2", "Аудитория", "", 0, null], ["318-2", "Библиотечный абонемент", "библиотека книги", 0, "https://www.vlsu.ru/sveden/objects"], ["323-2", "Аудитория", "", 0, null], ["325-2", "Аудитория", "", 0, null], ["331-2", "Аудитория", "", 0, null], ["332а-2", "Аудитория", "", 0, null], ["401-2", "Аудитория", "", 0, null], ["402-2", "Дирекция ИИТЭ", "директор деканат", 1, "https://iite.vlsu.ru/ob-institute/direkcija"], ["404-2", "Аудитория", "", 0, null], ["404а-2", "Аудитория", "", 0, null], ["406-2", "Кафедра информатики и защиты информации", "ИЗИ информационная безопасность заведующий", 2, "https://iite.vlsu.ru/kafedry/informatika-i-zashchita-informacii/kontakty-kafedry-izi"], ["407-2", "Кабинет безопасности жизнедеятельности", "БЖД", 0, "https://www.vlsu.ru/sveden/objects"], ["408-2", "Аудитория", "", 0, null], ["410-2", "Учебная аудитория", "мультимедиа", 0, "https://www.vlsu.ru/sveden/objects"], ["410а-2", "Заведующий лабораториями ИСПИ", "лаборатории кафедра", 0, "https://isse.cdo.vlsu.ru/contacts/"], ["412-2", "Аудитория", "", 0, null], ["414-2", "Аудитория", "", 0, null], ["415-2", "Кафедра информационных систем и программной инженерии", "ИСПИ секретарь", 3, "https://iite.vlsu.ru/kafedry/informacionnye-sistemy-i-programmnaja-inzhenerija/kontakty"], ["416-2", "Аудитория", "", 0, null], ["416б-2", "Центр информационной поддержки менеджмента", "ИСПИ", 0, "https://isse.cdo.vlsu.ru/contacts/"], ["418-2", "Аудитория", "", 0, null], ["422-2", "Аудитория", "", 0, null], ["423-2", "Аудитория", "", 0, null], ["424-2", "Компьютерная лаборатория", "компьютерный класс ПК", 0, "https://www.vlsu.ru/sveden/objects"], ["427а-2", "Аудитория", "", 0, null], ["427б-2", "Аудитория", "", 0, null], ["428-2", "Учебный кабинет", "мультимедиа", 0, "https://www.vlsu.ru/sveden/objects"], ["428а-2", "Заместители директора ИИТЭ", "дирекция деканат замдиректора", 0, "https://iite.vlsu.ru/ob-institute/direkcija"], ["501-2", "Библиотечный абонемент", "библиотека книги", 0, "https://www.vlsu.ru/sveden/objects"], ["509а-2", "Аудитория", "", 0, null], ["512в-2", "Аудитория", "", 0, null], ["514-2", "Аудитория", "", 0, null], ["515-2", "Учебный кабинет", "мультимедиа", 0, "https://www.vlsu.ru/sveden/objects"], ["519-2", "Аудитория", "", 0, null], ["521-2", "Аудитория", "", 0, null]];

function pref(key){try{return localStorage.getItem('iite-oneui-'+key)}catch{return null}}
function save(key,value){try{localStorage.setItem('iite-oneui-'+key,value)}catch{}}
const directionNames={ИБ:'Информационная безопасность'};
function subgroups(group){
 return groupsByName.get(group)?.subgroups??[];
}
function options(id,values,preferred,placeholder,label=String){
 const select=$(id);
 select.replaceChildren(new Option(placeholder,''),...[...new Set(values)].map(value=>new Option(label(value),value)));
 select.value=values.some(value=>String(value)===String(preferred))?String(preferred):'';
}
function readStudy(){
 try{
  const saved=JSON.parse(pref('study'));
  const entry=catalog.find(([course,direction,group])=>course===saved?.course&&direction===saved.direction&&group===saved.group);
  if(entry)return {...saved,subgroup:subgroups(saved.group).includes(saved.subgroup)?saved.subgroup:null};
 }catch{}
 try{
  const saved=JSON.parse(localStorage.getItem('iite-group'));
  const entry=catalog.find(row=>row[2]===saved?.name);
  if(entry){
   const [course,direction,group]=entry;
   return {course,direction,group,subgroup:null};
  }
 }catch{}
 return null;
}
let study=null;
function selectStudy(course,direction,group,subgroup){
 options('#course',catalog.map(row=>row[0]),course,'Выбери курс');
 const byCourse=catalog.filter(row=>row[0]===Number($('#course').value));
 options('#direction',byCourse.map(row=>row[1]),direction,'Выбери направление');
 $('#direction').disabled=!byCourse.length;
 const groups=byCourse.filter(row=>row[1]===$('#direction').value).map(row=>row[2]);
 options('#group',groups,group,'Выбери группу');
 $('#group').disabled=!groups.length;
 const available=subgroups($('#group').value);
 options('#subgroup',available,subgroup,'Все подгруппы',number=>number+'-я подгруппа');
 $('#subgroupField').hidden=!available.length;
 $('#saveStudy').disabled=!$('#group').value;
 $('#studyStatus').hidden=true;
}
for(const key of ['course','direction','group'])$('#'+key).onchange=()=>{
 selectStudy($('#course').value,key==='course'?'':$('#direction').value,key==='group'?$('#group').value:'',null);
};
$('#studyForm').onsubmit=event=>{
 event.preventDefault();
 const entry=catalog.find(([course,direction,group])=>course===Number($('#course').value)&&direction===$('#direction').value&&group===$('#group').value);
 if(!entry)return;
 const [course,direction,group]=entry;
 study={course,direction,group,subgroup:Number($('#subgroup').value)||null};
 const value=JSON.stringify(study);
 save('study',value);
 render();
 if(pref('study')!==value){
  $('#studyStatus').textContent='Браузер заблокировал сохранение. Выбор действует до закрытия страницы.';
  $('#studyStatus').hidden=false;
  return;
 }
 tab('schedule');
 $('#studyCard').focus();
};
function setTheme(dark){
 document.body.classList.toggle('dark',dark);
 $('#pTheme').textContent=dark?'Тёмная':'Светлая';
 mapController()?.setTheme(dark?'dark':'light');
}
setTheme(pref('theme')?pref('theme')==='dark':matchMedia('(prefers-color-scheme: dark)').matches);
function switchTheme(){setTheme(!document.body.classList.contains('dark'));save('theme',document.body.classList.contains('dark')?'dark':'light');}
function tab(key){
 if(key==='map') startMap();
 for(const btn of document.querySelectorAll('.dock button')){
  const active=btn.dataset.tab===key;
  $('#'+btn.dataset.tab).hidden=!active;
  if(active)btn.setAttribute('aria-current','page');else btn.removeAttribute('aria-current');
 }
 if(key==='profile'){
  selectStudy(study?.course,study?.direction,study?.group,study?.subgroup);
  $('#groupSearch').value='';
  $('#groupResults').replaceChildren();
 }
 window.scrollTo(0,0);
}
$('.dock').onclick=e=>{const btn=e.target.closest('button');if(btn)tab(btn.dataset.tab)};
function openStudy(){tab('profile');$(study?'#course':'#groupSearch').focus();}
function groupKey(value){return value.toLowerCase().replace(/[-–—\s]/g,'');}
function matchingGroups(){
 const query=groupKey($('#groupSearch').value);
 return query?catalog.filter(row=>groupKey(row[2]).includes(query)):[];
}
function chooseStudyGroup(entry){
 selectStudy(...entry,entry[2]===study?.group?study.subgroup:null);
 $('#groupSearch').value=entry[2];
 $('#groupResults').replaceChildren();
 $($('#subgroupField').hidden?'#saveStudy':'#subgroup').focus();
}
$('#groupSearch').oninput=()=>{
 const matches=matchingGroups();
 $('#groupResults').replaceChildren(...matches.slice(0,6).map(entry=>{
  const button=document.createElement('button');
  button.type='button';
  button.className='group-result';
  button.textContent=entry[2]+' · '+entry[0]+' курс';
  button.onclick=()=>chooseStudyGroup(entry);
  return button;
 }));
 if(!matches.length&&groupKey($('#groupSearch').value))$('#groupResults').textContent='Группа не найдена';
};
$('#groupSearch').onkeydown=event=>{
 if(event.key!=='Enter')return;
 event.preventDefault();
 const matches=matchingGroups();
 const entry=matches.find(row=>groupKey(row[2])===groupKey(event.target.value))??(matches.length===1?matches[0]:null);
 if(entry)chooseStudyGroup(entry);
};
$('#chooseGroup').onclick=openStudy;$('#studyCard').onclick=openStudy;
function normalizeRoom(text){
 return text.toLowerCase().replace(/ё/g,'е').replace(/[–—]/g,'-').trim();
}
function mapController(){return $('#buildingMap').contentWindow?.buildingMap;}
let pendingMapRoom=null;
function startMap(){
 const frame=$('#buildingMap');
 if(!frame.getAttribute('src')) frame.src=frame.dataset.src;
}
function showRoomOnMap(code,liveFloorId){
 pendingMapRoom={code,liveFloorId};
 startMap();
 applyMapRoom();
}
function applyMapRoom(){
 const map=mapController();
 if(!map||!pendingMapRoom)return;
 const {code,liveFloorId}=pendingMapRoom;
 pendingMapRoom=null;
 const roomCode=code.replace(/-2$/,'');
 const status=$('#mapStatus');
 floorRequest++;
 if(map.showRoom(roomCode)){
  status.hidden=true;
  $('#floorContent').replaceChildren();
  $('#buildingMap').scrollIntoView({block:'start'});
  return;
 }
 status.textContent='Кабинет '+code+' на плане пока не найден.';
 status.hidden=false;
 if(liveFloorId)loadFloor(liveFloorId,code);
}
$('#buildingMap').addEventListener('load',()=>{
 const map=mapController();
 if(!map){
  const status=$('#mapStatus');
  status.textContent='Не удалось открыть карту корпуса.';
  status.hidden=false;
  return;
 }
 map.setTheme(document.body.classList.contains('dark')?'dark':'light');
 const hadSelection=Boolean(pendingMapRoom);
 applyMapRoom();
 if(!hadSelection)searchRooms();
});
let roomRequest=0;
async function searchRooms(){
 const request=++roomRequest;
 const query=normalizeRoom($('#roomSearch').value);
 const results=$('#roomResults');
 results.hidden=true;
 results.replaceChildren();
 if(!query)return;
 const exact=rooms.find(([code])=>normalizeRoom(code)===query);
 const terms=query.split(/\s+/).filter(Boolean);
 let matches=exact ? [exact] : rooms.filter(([code,title,words])=>{
  const hay=normalizeRoom(code+' '+title+' '+words);
  return terms.every(term=>hay.includes(term));
 });
 const map=mapController();
 if(map && !exact){
  const mapQuery=query.replace(/-2$/,'');
  const knownCodes=new Set(matches.map(([code])=>normalizeRoom(code)));
  for(const room of map.searchRooms(mapQuery)){
   if(!room.code || !map.hasRoom(room.code))continue;
   if(query.endsWith('-2') && normalizeRoom(room.code)!==mapQuery)continue;
   const code=room.code+'-2';
   const key=normalizeRoom(code);
   if(knownCodes.has(key))continue;
   knownCodes.add(key);
   matches.push([code,room.title,'',0,null]);
  }
 }
 const liveRooms=new Map();
 if(query.length<=40){
  try{
   const result=await api('rooms?query='+encodeURIComponent(query));
   if(request!==roomRequest)return;
   for(const room of result.items){
    const key=normalizeRoom(room.code);
    if(!key.endsWith('-2'))continue;
    if(/-2$/.test(query)&&key!==query)continue;
    liveRooms.set(key,room);
    if(!matches.some(row=>normalizeRoom(row[0])===key))matches.push([room.code,'Аудитория','',0,null]);
   }
  }catch{
   if(request!==roomRequest)return;
  }
 }
 results.hidden=false;
 results.replaceChildren(...matches.map(([code,title])=>{
  const row=document.createElement('button');
  row.type='button';
  row.className='place';
  const num=document.createElement('b');
  num.textContent=code;
  const label=document.createElement('span');
  label.className='place-info';
  const name=document.createElement('span');
  name.className='place-name';
  name.textContent=title;
  label.append(name);
  const live=liveRooms.get(normalizeRoom(code));
  if(live?.floor!=null){
   const floor=document.createElement('small');
   floor.textContent=live.floor+' этаж';
   label.append(floor);
  }
  row.append(num,label);
  row.onclick=()=>{
   $('#roomSearch').blur();
   results.hidden=true;
   showRoomOnMap(code,live?.floor_id);
  };
  return row;
 }));
 if(!matches.length)results.textContent='Совпадений пока нет. Попробуй номер или сокращение кафедры.';
}
let floorRequest=0;
async function loadFloor(id,roomCode){
 const request=++floorRequest;
 const panel=$('#floorContent');
 panel.textContent='Загружаем этаж…';
 try{
  const result=await api('floors/'+id+'/map');
  if(request!==floorRequest)return;
  const heading=document.createElement('p');
  heading.textContent=result.floor.number+' этаж';
  const list=document.createElement('div');
  list.replaceChildren(...result.rooms.filter(room=>/-2$/.test(room.code)).map(room=>{
   const item=document.createElement('div');
   item.textContent=room.code;
   if(room.code===roomCode)item.className='selected-room';
   return item;
  }));
  panel.replaceChildren(heading,list);
 }catch{
  if(request===floorRequest)panel.textContent='Не удалось загрузить этаж.';
 }
}
function addRoom(code){
 if(!rooms.some(row=>normalizeRoom(row[0])===normalizeRoom(code))){
  rooms.push([code,'Аудитория','',0,null]);
 }
}
function lessonType(code,name){
 const value=String(code??'').trim().toLowerCase();
 const label=String(name??'').trim().toLowerCase();
 if(value==='лк'||label==='лекция')return 'Лекция';
 if(value==='пр'||label.startsWith('практи'))return 'Практическая работа';
 if(value==='лб'||label.startsWith('лаборатор'))return 'Лабораторная работа';
 return String(name??'').trim();
}
function lessonMeta(r){
 return [r[8],r[7]?'подгр. '+r[7]:''].filter(Boolean).join(' · ');
}
function roomLinks(value){
 return (value??'').split(',').map(code=>code.trim()).filter(Boolean).map(code=>{
  const building=code.match(/-(\d+)$/)?.[1];
  const label=escapeText(code);
  if(building==='2')return '<button type="button" class="room-link" data-room="'+escapeText(code)+'">'+label+'</button>';
  return '<span class="room-link room-static">'+label+'</span>';
 }).join('');
}
document.body.addEventListener('click',event=>{
 const button=event.target.closest('button[data-room]');
 if(!button)return;
 if($('dialog').open)$('dialog').close();
 tab('map');
 addRoom(button.dataset.room);
 $('#roomSearch').value=button.dataset.room;
 floorRequest++;
 $('#floorContent').replaceChildren();
 searchRooms();
 showRoomOnMap(button.dataset.room);
});
$('#roomSearch').onfocus=()=>{
 if($('#roomResults').hidden&&$('#roomSearch').value.trim())searchRooms();
};
$('#roomSearch').oninput=()=>{
 floorRequest++;
 $('#floorContent').replaceChildren();
 $('#mapStatus').hidden=true;
 $('#roomResults').replaceChildren();
 searchRooms();
};
$('#roomSearch').onkeydown=event=>{
 if(event.key!=='Enter')return;
 const firstResult=$('#roomResults:not([hidden]) button');
 if(firstResult){
  event.preventDefault();
  firstResult.click();
 }
};
searchRooms();tab('schedule');
async function render(){
 const request=++scheduleRequest;
 $('#setup').hidden=Boolean(study);
 $('#scheduleContent').hidden=!study;
 if(!study||!weeks.length)return;
 $('#studyGroup').textContent=study.group+(study.subgroup!==null?' · '+study.subgroup+'-я подгруппа':subgroups(study.group).length?' · Все подгруппы':'');
 $('#studyDirection').textContent=study.course+' курс · '+(directionNames[study.direction]??study.direction);
 const {week_number:number,date_from:start,date_to:end,week_type:type}=weeks[week];
 const startDay=(Date.parse(start)-monday(week))/dayMs;
 const endDay=(Date.parse(end)-monday(week))/dayMs;
 dates=Array.from({length:7},(_,i)=>dateLabel.format(monday(week)+i*dayMs));
 $('#date').textContent=weekly?'Неделя '+number:dates[day];
 $('#subtitle').textContent=(weekly?dateLabel.format(Date.parse(start))+' - '+dateLabel.format(Date.parse(end)):names[day]+' · '+number+' неделя')+' · '+type;
 $('#weekNav').hidden=!weekly;
 $('#prevWeek').disabled=week===0;
 $('#nextWeek').disabled=week===weeks.length-1;
 $('#currentWeek').disabled=currentWeek()<0||week===currentWeek();
 syncDayStrip();
 $('#dayMode').setAttribute('aria-pressed',!weekly);
 $('#weekMode').setAttribute('aria-pressed',weekly);
 displayedRows=[];
 featuredMarkup='';
 $('#featured').replaceChildren();
 $('#lessons').textContent='Загружаем расписание…';
 const params=new URLSearchParams({group_id:groupsByName.get(study.group).id,date_from:start,date_to:end});
 if(study.subgroup!==null)params.set('subgroup',study.subgroup);
 let rows;
 try{
  const result=await api('schedule?'+params);
  if(request!==scheduleRequest)return;
  rows=displayedRows=result.days.flatMap(({lessons})=>lessons.map(lesson=>[
   lesson.day_of_week,lesson.lesson_number,String(lesson.start_time??'').slice(0,5),
   String(lesson.end_time??'').slice(0,5),lesson.subject,lesson.teachers,lesson.classrooms,lesson.subgroup,lessonType(lesson.lesson_type_code,lesson.lesson_type),
  ]));
 }catch{
  if(request!==scheduleRequest)return;
  $('#lessons').innerHTML='<p class="empty">Расписание временно недоступно.</p><button class="study-action" type="button">Повторить</button>';
  $('#lessons button').onclick=render;
  return;
 }
 updateFeatured();
 $('#lessons').innerHTML=(weekly?dates.map((_,i)=>i).slice(startDay,endDay+1):[day]).map(i=>{
 const items=rows.map((r,n)=>r[0]===i+1?'<div class="lesson-entry" data-type="'+escapeText(r[8])+'"><button class="lesson" data-index="'+n+'"><span><b>'+r[2]+'</b><small>'+r[3]+'</small></span><span class="title">'+escapeText(r[4])+'<small>'+escapeText(lessonMeta(r))+'</small></span></button><div class="room-links">'+roomLinks(r[6])+'</div></div>':'').join('');
 return (weekly?'<h3 class="weektitle">'+names[i]+', '+dates[i]+'</h3>':'')+'<div class="list">'+(items||'<p class="empty">Пар нет</p>')+'</div>';
 }).join('');
}
const universityTime=new Intl.DateTimeFormat('en-GB',{
 timeZone:'Europe/Moscow',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
});
let featuredMarkup='';
function updateFeatured(){
 const featured=$('#featured');
 if(weekly||!weeks.length||!displayedRows.length)return;
 const lessons=displayedRows.filter(row=>row[0]===day+1)
  .sort((a,b)=>a[2].localeCompare(b[2])||a[1]-b[1]);
 const first=lessons[0];
 if(!first)return;
 const selectedDate=new Date(monday(week)+day*dayMs).toISOString().slice(0,10);
 const now=new Date();
 const today=selectedDate===universityDate.format(now);
 const time=universityTime.format(now);
 let cards=[['Первая пара',first]];
 if(today&&time>=first[2]){
  const current=lessons.filter(row=>row[2]<=time&&time<row[3]);
  const next=lessons.find(row=>time<row[2]);
  cards=current.map(row=>['Текущая пара',row]);
  if(next)cards.push(...lessons.filter(row=>row[2]===next[2]).map(row=>['Следующая пара',row]));
 }
 const markup=cards.map(([label,row])=>'<article class="hero"><button class="hero-details" type="button" data-index="'+displayedRows.indexOf(row)+'" aria-label="'+escapeText('Подробнее: '+row[4])+'"></button><small>'+label+' · '+escapeText(row[2])+' - '+escapeText(row[3])+'</small><h2>'+escapeText(row[4])+'</h2><p class="kind">'+escapeText(lessonMeta(row))+'</p><div class="hero-footer"><p>'+escapeText(row[5])+'</p><div class="room-links">'+(roomLinks(row[6])||'<span>Кабинет не указан</span>')+'</div></div></article>').join('')||'<p class="empty">На сегодня пары закончились.</p>';
 if(markup!==featuredMarkup){
  featuredMarkup=markup;
  featured.innerHTML=markup;
 }
}
setInterval(updateFeatured,1000);
document.addEventListener('visibilitychange',()=>{
 if(!document.hidden)updateFeatured();
});
const dayStrip=$('.days');
const monthLabel=new Intl.DateTimeFormat('ru-RU',{timeZone:'UTC',month:'long'});
let dayStripWeeks=null;
function syncDayStrip(){
 if(dayStripWeeks!==weeks){
  dayStripWeeks=weeks;
  dayStrip.innerHTML=weeks.map(({date_from:start,date_to:end,week_number:number},index)=>{
   const weekStart=monday(index);
   const days=['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map((name,i)=>{
    const date=new Date(weekStart+i*dayMs);
    const iso=date.toISOString().slice(0,10);
    return '<button type="button" data-day="'+i+'" '+(iso<start||iso>end?'disabled ':'')+
     'aria-label="'+name+', '+dateLabel.format(date)+'"><small>'+name+'</small><b>'+date.getUTCDate()+'</b></button>';
   }).join('');
   return '<div class="days-page" data-week="'+index+'" role="group" aria-label="Неделя '+number+'">'+days+'</div>';
  }).join('');
 }
 for(const button of dayStrip.querySelectorAll('[data-day]')){
  button.setAttribute('aria-pressed',!weekly&&Number(button.dataset.day)===day&&Number(button.parentElement.dataset.week)===week);
 }
 updateVisibleMonth();
}
function updateVisibleMonth(){
 const label=$('#daysMonth');
 const current=currentWeek();
 const visibleWeek=dayStrip.clientWidth ? Math.round(dayStrip.scrollLeft/dayStrip.clientWidth) : week;
 $('#today').hidden=weekly||current<0||(week===current&&day===todayIndex(current)&&visibleWeek===current);
 if(!dayStrip.clientWidth||!weeks.length){
  label.hidden=true;
  return;
 }
 const index=Math.max(0,Math.min(weeks.length-1,visibleWeek));
 const selectedMonth=monthLabel.format(monday(week)+day*dayMs);
 // Thursday determines the month for a week that spans two months.
 const visibleMonth=monthLabel.format(monday(index)+3*dayMs);
 label.textContent=visibleMonth;
 label.hidden=index===week||visibleMonth===selectedMonth;
}
dayStrip.addEventListener('scroll',updateVisibleMonth,{passive:true});
let wheelReadyAt=0;
function scrollToSelectedWeek(){
 if(dayStrip.children[week]&&dayStrip.clientWidth){
  dayStrip.scrollTo({left:week*dayStrip.clientWidth});
  updateVisibleMonth();
 }
}
let dayStripWidth=0;
new ResizeObserver(()=>{
 const width=dayStrip.clientWidth;
 if(!width||width===dayStripWidth)return;
 const visibleWeek=dayStripWidth ? Math.round(dayStrip.scrollLeft/dayStripWidth) : week;
 dayStripWidth=width;
 dayStrip.scrollTo({left:visibleWeek*width});
 updateVisibleMonth();
}).observe(dayStrip);
dayStrip.addEventListener('wheel',event=>{
 if(event.ctrlKey||Math.abs(event.deltaX)>=Math.abs(event.deltaY))return;
 const index=Math.round(dayStrip.scrollLeft/dayStrip.clientWidth)+Math.sign(event.deltaY);
 if(index<0||index>=weeks.length)return;
 event.preventDefault();
 const now=performance.now();
 if(now<wheelReadyAt)return;
 wheelReadyAt=now+350;
 dayStrip.scrollTo({left:index*dayStrip.clientWidth,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
},{passive:false});
dayStrip.onclick=event=>{
 const button=event.target.closest('button[data-day]');
 if(button&&!button.disabled){
  week=Number(button.parentElement.dataset.week);
  day=Number(button.dataset.day);
  weekly=false;
  render();
  scrollToSelectedWeek();
 }
};
dayStrip.addEventListener('keydown',event=>{
 if(event.key!=='ArrowLeft'&&event.key!=='ArrowRight')return;
 event.preventDefault();
 showWeek(week+(event.key==='ArrowRight'?1:-1));
 dayStrip.querySelector('[aria-pressed=true]:not(:disabled)')?.focus({preventScroll:true});
});
function showWeek(index){
 if(index<0||index>=weeks.length)return;
 week=index;
 day=currentWeek()===week?todayIndex(week):(Date.parse(weeks[week].date_from)-monday(week))/dayMs;
 render();
 scrollToSelectedWeek();
}
$('#prevWeek').onclick=()=>showWeek(week-1);
$('#nextWeek').onclick=()=>showWeek(week+1);
$('#currentWeek').onclick=()=>showWeek(currentWeek());
$('#today').onclick=()=>{
 showWeek(currentWeek());
 $('.days [aria-pressed=true]')?.focus();
};
$('#theme').onclick=switchTheme;$('#pTheme').onclick=switchTheme;
$('#dayMode').onclick=()=>{weekly=false;render()};$('#weekMode').onclick=()=>{weekly=true;render()};
function openLesson(index){
 const row=displayedRows[index];
 if(!row)return;
 $('#detailTime').textContent=dates[row[0]-1]+' · '+row[1]+' пара · '+row[2]+' - '+row[3];
 $('#detailTitle').textContent=row[4];
 $('#detailBody').textContent=[row[5],row[8],row[7]?'Подгруппа '+row[7]:''].filter(Boolean).join(' · ');
 $('#detailRooms').innerHTML=roomLinks(row[6]);
 $('dialog').showModal();
}
for(const selector of ['#lessons','#featured']){
 $(selector).onclick=event=>{
  const button=event.target.closest('button[data-index]');
  if(button)openLesson(Number(button.dataset.index));
 };
}
$('#close').onclick=()=>$('dialog').close();
async function initialize(){
 $('#chooseGroup').disabled=true;
 $('#groupSearch').disabled=true;
 $('#startupStatus').textContent='Загружаем группы…';
 $('#retryStartup').hidden=true;
 try{
  const config=await api('miniapp');
  weeks=config.weeks;
  groupsByName=new Map(config.groups.map(group=>[group.name,group]));
  catalog=config.groups.map(group=>[group.course,group.direction_code,group.name]);
 }catch{
  $('#startupStatus').textContent='Сервер расписания временно недоступен.';
  $('#retryStartup').hidden=false;
  return;
 }
 if(!weeks.length||!catalog.length){
  $('#startupStatus').textContent='Расписание пока не загружено.';
  $('#retryStartup').hidden=false;
  return;
 }
 study=readStudy();
 const current=currentWeek();
 const today=universityDate.format(new Date());
 week=current>=0?current:today<weeks[0].date_from?0:weeks.length-1;
 $('#startupStatus').textContent='Выбери группу, чтобы увидеть свои пары.';
 $('#chooseGroup').disabled=false;
 $('#groupSearch').disabled=false;
 if(!$('#profile').hidden)selectStudy(study?.course,study?.direction,study?.group,study?.subgroup);
 showWeek(week);
}
$('#retryStartup').onclick=initialize;
initialize();

