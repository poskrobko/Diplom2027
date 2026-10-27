// TO-BE (диплом, новый процесс): импорт справочника из файла CSV/JSON
module.exports = {
  id: 'tobe_import_d', file: '2-7-tobe-import', title: 'Модель TO-BE процесса «Импорт данных в базу знаний»',
  pools: [{
    id: 'P_Main', name: 'ТурПодбор: импорт данных в базу знаний',
    lanes: [
      { id: 'L_E', name: 'Эксперт', extraTop: 46 },
      { id: 'L_S', name: 'Система ТурПодбор' },
      { id: 'L_AI', name: 'Интеллектуальный сервис' },
    ],
    nodes: [
      { id: 'S1', type: 'start', name: 'Подготовлен файл справочника', lane: 'L_E', col: 0, hl: true },
      { id: 'T1', type: 'user', name: 'Загрузить файл CSV или JSON, указать тип объектов', lane: 'L_E', col: 1, hl: true },
      { id: 'S2', type: 'service', name: 'Разобрать файл и проверить записи по правилам валидации', lane: 'L_S', col: 2, hl: true },
      { id: 'G1', type: 'xor', name: 'Есть ошибки?', lane: 'L_S', col: 3, hl: true, labelPos: 'bottom' },
      { id: 'T2', type: 'user', name: 'Изучить протокол ошибок', lane: 'L_E', col: 3, hl: true },
      { id: 'G2', type: 'xor', name: 'Решение эксперта', lane: 'L_E', col: 4, hl: true, labelPos: 'bottom' },
      { id: 'G3', type: 'xor', lane: 'L_S', col: 5, hl: true },
      { id: 'S3', type: 'service', name: 'Сопоставить записи по естественным ключам, добавить и обновить объекты', lane: 'L_S', col: 6, hl: true },
      { id: 'S4', type: 'service', name: 'Сохранить задание импорта и протокол', lane: 'L_S', col: 7, hl: true },
      { id: 'A1', type: 'service', name: 'Построить векторы новых и изменённых достопримечательностей', lane: 'L_AI', col: 8, hl: true, w: 180 },
      { id: 'S5', type: 'service', name: 'Сохранить векторы', lane: 'L_S', col: 9, hl: true },
      { id: 'T3', type: 'user', name: 'Просмотреть итоги импорта', lane: 'L_E', col: 10, hl: true },
      { id: 'E1', type: 'end', name: 'Импорт завершён', lane: 'L_E', col: 11, hl: true },
    ],
    flows: [
      { from: 'S1', to: 'T1' }, { from: 'T1', to: 'S2' }, { from: 'S2', to: 'G1' },
      { from: 'G1', to: 'T2', name: 'Да' },
      { from: 'G1', to: 'G3', name: 'Нет' },
      { from: 'T2', to: 'G2' },
      { from: 'G2', to: 'T1', name: 'Исправить файл', exit: 'T', entry: 'T', via: -0.62 },
      { from: 'G2', to: 'G3', name: 'Только верные', exit: 'R', entry: 'T', labelPos: { dx: 52, dy: 22 } },
      { from: 'G3', to: 'S3' }, { from: 'S3', to: 'S4' }, { from: 'S4', to: 'A1' }, { from: 'A1', to: 'S5' },
      { from: 'S5', to: 'T3' }, { from: 'T3', to: 'E1' },
    ],
  }],
};
