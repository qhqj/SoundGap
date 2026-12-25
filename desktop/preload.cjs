const { contextBridge, ipcRenderer, webUtils } = require('electron');
contextBridge.exposeInMainWorld('sg', {
  flush: (project) => ipcRenderer.sendSync('sg-recover', project),
  call: (op, data = {}) => ipcRenderer.invoke('sg', op, JSON.parse(JSON.stringify(data))),
  drop: (file) => ipcRenderer.invoke('sg', 'drop', webUtils.getPathForFile(file)),
  listen: (f) => ipcRenderer.on('update', (_, data) => f(data)),
});
