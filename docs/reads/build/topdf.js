// cscript //nologo topdf.js <in.docx> <out.pdf>   (Windows Script Host, late-bound Word automation)
var docx = WScript.Arguments(0), pdf = WScript.Arguments(1);
var w = new ActiveXObject("Word.Application");
w.Visible = false;
w.DisplayAlerts = 0;
try {
  var d = w.Documents.Open(docx, false, false, false);
  var i;
  for (i = 1; i <= d.TablesOfContents.Count; i++) d.TablesOfContents(i).Update();
  d.Fields.Update();
  for (i = 1; i <= d.TablesOfContents.Count; i++) d.TablesOfContents(i).Update();
  d.Save();
  d.ExportAsFixedFormat(pdf, 17, false, 0, 0, 1, 1, 0, true, true, 1);
  WScript.Echo("ok pages=" + d.ComputeStatistics(2));
  d.Close(false);
} catch (e) {
  WScript.Echo("error: " + e.message);
} finally {
  w.Quit();
}
