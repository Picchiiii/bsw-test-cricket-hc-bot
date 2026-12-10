# Rebuilding the guides in docs/reads

The two Word guides are generated from the code and from the website's `assets/guide.json`, so they stay
accurate. Rebuild them after a change that players or developers would notice.

Needs Node.js, Python, and Microsoft Word on Windows (only for the PDF step).

```bash
cd docs/reads/build
npm install --no-save docx                     # once; node_modules is git-ignored

# 1. facts about the code (modules, tests, config keys, commands); run from the tests folder
cd ../../../tests && python ../docs/reads/build/facts.py ../docs/reads/build/facts.json && cd ../docs/reads/build

# 2. the Word documents
node dev_guide.js    ../../.. facts.json ../BSW_Test_Cricket_Developer_Guide.docx
node player_guide.js ../../..            ../BSW_Test_Cricket_Player_Guide.docx

# 3. the PDFs (Word fills in the table of contents and exports)
cscript //nologo topdf.js "%CD%\..\BSW_Test_Cricket_Developer_Guide.docx" "%CD%\..\BSW_Test_Cricket_Developer_Guide.pdf"
cscript //nologo topdf.js "%CD%\..\BSW_Test_Cricket_Player_Guide.docx"    "%CD%\..\BSW_Test_Cricket_Player_Guide.pdf"
```

`topdf.js` needs full Windows paths. The commands and features come from
`website/BSW Test Cricket Bot Website/assets/guide.json`. Edit that file (not the guides) when a public
command changes. The explanations of how the code works are written in `dev_guide.js`.
