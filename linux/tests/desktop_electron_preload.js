'use strict';
const {ipcRenderer} = require('electron');
window.addEventListener('DOMContentLoaded', () => {
  const input = document.querySelector('textarea');
  input.addEventListener('input', () => ipcRenderer.send('test-text', input.value));
  input.addEventListener('keydown', event => {
    if (event.key === 'F12') { event.preventDefault(); ipcRenderer.send('test-screenshot'); }
  });
});
