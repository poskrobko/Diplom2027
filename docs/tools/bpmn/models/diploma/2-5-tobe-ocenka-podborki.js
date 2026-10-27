// TO-BE (диплом, новый процесс): оценка подборки и корректировка профиля
module.exports = {
  id: 'tobe_rating_d', file: '2-5-tobe-ocenka-podborki', title: 'Модель TO-BE процесса «Оценка подборки и корректировка профиля»',
  pools: [{
    id: 'P_Main', name: 'ТурПодбор: оценка подборки и корректировка профиля',
    lanes: [
      { id: 'L_T', name: 'Турист' },
      { id: 'L_S', name: 'Система ТурПодбор' },
      { id: 'L_AI', name: 'Интеллектуальный сервис' },
    ],
    nodes: [
      { id: 'S1', type: 'start', name: 'Поездка состоялась', lane: 'L_T', col: 0, hl: true },
      { id: 'T1', type: 'user', name: 'Открыть подборку и оценить её элементы', lane: 'L_T', col: 1, hl: true },
      { id: 'S2', type: 'service', name: 'Сохранить оценку подборки', lane: 'L_S', col: 2, hl: true },
      { id: 'A1', type: 'service', name: 'Рассчитать предлагаемую корректировку весов профиля', lane: 'L_AI', col: 3, hl: true },
      { id: 'S3', type: 'service', name: 'Сформировать сравнение текущих и предлагаемых весов', lane: 'L_S', col: 4, hl: true },
      { id: 'T2', type: 'user', name: 'Просмотреть предлагаемые изменения весов', lane: 'L_T', col: 4, hl: true },
      { id: 'G1', type: 'xor', name: 'Принять изменения?', lane: 'L_T', col: 5, hl: true },
      { id: 'E2', type: 'end', name: 'Веса без изменений', lane: 'L_T', col: 6, hl: true },
      { id: 'S4', type: 'service', name: 'Сохранить новую версию профиля', lane: 'L_S', col: 6, hl: true },
      { id: 'E1', type: 'end', name: 'Профиль обновлён', lane: 'L_S', col: 7, hl: true },
    ],
    flows: [
      { from: 'S1', to: 'T1' }, { from: 'T1', to: 'S2' }, { from: 'S2', to: 'A1' }, { from: 'A1', to: 'S3' },
      { from: 'S3', to: 'T2' }, { from: 'T2', to: 'G1' },
      { from: 'G1', to: 'E2', name: 'Нет' },
      { from: 'G1', to: 'S4', name: 'Да' },
      { from: 'S4', to: 'E1' },
    ],
  }],
  annotations: [
    { id: 'N1', pool: 'P_Main', target: 'T2', text: 'Изменения применяются только после подтверждения туристом', lane: 'L_T', col: 2, row: 0, dx: 30, w: 190 },
  ],
};
