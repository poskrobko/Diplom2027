// Браузер для рендера хранится внутри docs/tools/bpmn (не в профиле пользователя)
const { join } = require('path');
module.exports = { cacheDirectory: join(__dirname, '.cache', 'puppeteer') };
