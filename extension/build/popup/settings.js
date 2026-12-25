const input = document.querySelector('#backend')

chrome.storage.local.get(['backendUrl'], state => {
  input.value = state.backendUrl || 'http://127.0.0.1:8080'
})

input.addEventListener('change', () => {
  chrome.storage.local.set({ backendUrl: input.value.trim() })
})
