# Troubleshooting

The log is `kural.log` in the data folder (Settings shows where). It is replaced at every start.

| Problem | What to do |
|---|---|
| The first start stops | Usually the connection. Start Kural again; it continues where it stopped. |
| It keeps stopping at the same place | Delete `.tools` and `backend/.venv` in the project folder and start again. Your voices are not in there. |
| "The download is damaged" | Something on the network changed the file. Try again, or use another network. |
| The first result takes very long | A model that was not part of the first download is being fetched, 0.1 to 3 GB each. This happens once. |
| "A speech model could not be downloaded" | Check the connection, and that huggingface.co is not blocked. |
| Kural cannot use the microphone (Mac) | System Settings, Privacy & Security, Microphone: turn it on for Terminal or Electron, then restart Kural. |
| Kural cannot use the microphone (Windows) | Settings, Privacy & security, Microphone: allow desktop apps. |
| My microphone is not in the list | Press the round arrow next to the list. For a Bluetooth microphone, first check that it is connected in your system sound settings. |
| The level bar does not move | Choose another microphone from the list. *System default* follows your system sound settings. On a Mac, a silent bar can also mean that access was refused; see above. |
| Speech sounds garbled or is only noise | Settings: run the models on *The processor only*. |
| Speech is slow | Set the English voice to *Fast*. On a PC with an NVIDIA card, install the driver, delete `backend/.venv`, and start Kural again. |
| The voice does not sound like you | Record again in a quieter room, for the full 60 seconds, in the language you will use. |
| "The computer ran out of memory", or the backend stops | Close other apps. If you chose models yourself in Settings, set them back to *Automatic*; if they already are, choose *Fast* and *Small*. |
| Words are missing in Tamil | Write English words in Tamil script. |
| The original video does not play in the preview | Some formats (AVI, some MKV) cannot be previewed. Dubbing still works, and the dub always plays. |
| The transcript is wrong or empty | Check that *Language spoken* is right. Mixed languages in one file are not handled well. |
| The database does not start | Make sure no other Kural is running, then restart the computer. If you use `DATABASE_URL`, check that the server is running. |
| Mac: "Kural.command cannot be opened" | Right-click it and choose Open. |
| Windows: a file name is too long | Clone into a short path such as `C:\Kural`. |
| Linux: the window does not open and mentions the sandbox | Start Kural from a terminal, so it can ask for your password. |
| An agent does not see Kural | Kural must be open, with *Allow agents to connect* turned on. After changing an agent's settings file, quit the agent completely and open it again. |
| An agent says the key is missing, wrong or deleted | Make a new key on the Agents page and copy the steps again. |
| Mac: the Claude app cannot start Kural's server | If the project is on an external disk, allow Claude under System Settings, Privacy & Security, Files and Folders. If you moved the project folder, copy the steps again. |
| The sung vocal does not sound like me | Leave Pitch on *Automatic*. If you made the take before the singing model was added, sing it again: old takes do not change. |
| The sung vocal sounds rough | Try another take, and turn the vocal down a little in the mix. Songs with one dry lead vocal work best. A voice recorded in a quiet room also helps. |
| Some music is left in the vocal, or the other way round | No splitter is perfect. Better recordings, such as WAV or FLAC instead of a low-quality MP3, split more cleanly. |
