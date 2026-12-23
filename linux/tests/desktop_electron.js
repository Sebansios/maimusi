'use strict';
const {app, BrowserWindow, ipcMain} = require('electron');
const fs = require('fs');
const path = require('path');
app.commandLine.appendSwitch('disable-gpu');
app.whenReady().then(() => {
  const win = new BrowserWindow({width: 600, height: 220, title: 'Maimusi Isolated Electron Test',
    webPreferences: {sandbox: true, contextIsolation: true, nodeIntegration: false,
      preload: path.join(__dirname, 'desktop_electron_preload.js')}});
  ipcMain.on('test-text', (event, text) => {
    if (event.sender === win.webContents && typeof text === 'string') fs.writeFileSync(process.env.TEST_RESULT, text);
  });
  ipcMain.on('test-screenshot', async (event) => {
    if (event.sender === win.webContents) fs.writeFileSync(process.env.TEST_SCREEN, (await win.capturePage()).toPNG());
  });
  win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent('<!doctype html><title>Maimusi Isolated Electron Test</title><textarea autofocus style="width:95%;height:140px;font-size:20px"></textarea>'));
});
app.on('window-all-closed', () => app.quit());
