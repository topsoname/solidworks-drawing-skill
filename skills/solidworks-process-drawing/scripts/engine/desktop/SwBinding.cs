using System;using System.IO;using System.Diagnostics;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Runtime.InteropServices.ComTypes;using SolidWorks.Interop.sldworks;
public static class BrokerSwBinding {
 [DllImport("ole32.dll")]static extern int GetRunningObjectTable(int r,out IRunningObjectTable t);
 [DllImport("ole32.dll")]static extern int CreateBindCtx(int r,out IBindCtx c);
 public static void Identity(int pid,long created,string exe){var p=Process.GetProcessById(pid);if(p.HasExited||p.StartTime.ToUniversalTime().ToFileTimeUtc()!=created||!string.Equals(Path.GetFullPath(p.MainModule.FileName),Path.GetFullPath(exe),StringComparison.OrdinalIgnoreCase))throw new Exception("PID/start/exe identity changed");}
 public static ISldWorks Bind(int pid,long created,string exe){Identity(pid,created,exe);IRunningObjectTable rot;IBindCtx ctx;GetRunningObjectTable(0,out rot);CreateBindCtx(0,out ctx);IEnumMoniker en;rot.EnumRunning(out en);var one=new IMoniker[1];ISldWorks found=null;IntPtr previous=IntPtr.Zero;
  try{while(en.Next(1,one,IntPtr.Zero)==0){object ob=null;try{string n;one[0].GetDisplayName(ctx,null,out n);if(n!="SolidWorks_PID_"+pid)continue;rot.GetObject(one[0],out ob);var sw=ob as ISldWorks;if(sw==null||sw.GetProcessID()!=pid)throw new Exception("Observed ROT PID mismatch");var ptr=Marshal.GetIUnknownForObject(sw);try{if(found!=null&&ptr!=previous)throw new Exception("Ambiguous duplicate ROT identity");previous=ptr;found=sw;ob=null;}finally{Marshal.Release(ptr);}}finally{if(ob!=null&&Marshal.IsComObject(ob))Marshal.ReleaseComObject(ob);Marshal.ReleaseComObject(one[0]);}}}
  finally{Marshal.ReleaseComObject(en);Marshal.ReleaseComObject(ctx);Marshal.ReleaseComObject(rot);}
  if(found==null)throw new Exception("Exact ROT entry not ready on worker desktop");Identity(pid,created,exe);return found;
 }

 [DllImport("user32.dll")]static extern bool EnumThreadWindows(uint tid, EnumWindow cb, IntPtr p);
 [DllImport("user32.dll")]static extern bool EnumChildWindows(IntPtr parent,EnumWindow cb,IntPtr p);
 delegate bool EnumWindow(IntPtr h,IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int GetWindowText(IntPtr h,System.Text.StringBuilder b,int n);
 [DllImport("user32.dll")]static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")]static extern bool IsWindowEnabled(IntPtr h);
 public static object[] DiagnosticWindows(int pid){var rows=new List<object>();foreach(ProcessThread t in Process.GetProcessById(pid).Threads){EnumThreadWindows((uint)t.Id,(h,p)=>{var b=new System.Text.StringBuilder(1024);GetWindowText(h,b,b.Capacity);rows.Add(new Dictionary<string,object>{{"handle",h.ToInt64()},{"title",b.ToString()},{"visible",IsWindowVisible(h)},{"enabled",IsWindowEnabled(h)}});if(IsWindowVisible(h)){EnumChildWindows(h,(ch,cp)=>{var cb=new System.Text.StringBuilder(2048);GetWindowText(ch,cb,cb.Capacity);if(cb.Length>0)rows.Add(new Dictionary<string,object>{{"parent",h.ToInt64()},{"handle",ch.ToInt64()},{"title",cb.ToString()}});return true;},IntPtr.Zero);}return true;},IntPtr.Zero);}return rows.ToArray();}
 public static bool Ready(object app){var sw=(ISldWorks)app;return sw.StartupProcessCompleted;}
 public static void Show(object app){var sw=(ISldWorks)app;sw.Visible=true;}
 public static object[] Documents(object app){var sw=(ISldWorks)app;var rows=new List<object>();foreach(var ob in(object[])(sw.GetDocuments()??new object[0])){var d=(IModelDoc2)ob;rows.Add(new Dictionary<string,object>{{"path",d.GetPathName()},{"title",d.GetTitle()},{"dirty",d.GetSaveFlag()}});}return rows.ToArray();}
 public static void CloseSavedOwned(object app,string root){var sw=(ISldWorks)app;root=Path.GetFullPath(root).TrimEnd('\\','/')+Path.DirectorySeparatorChar;var paths=new List<string>();foreach(var ob in(object[])(sw.GetDocuments()??new object[0])){var d=(IModelDoc2)ob;string p=d.GetPathName();if(string.IsNullOrEmpty(p)||!Path.GetFullPath(p).StartsWith(root,StringComparison.OrdinalIgnoreCase)||d.GetSaveFlag())throw new Exception("Release refused: unsaved, unnamed or outside-workspace document");paths.Add(Path.GetFullPath(p));}
  // Close drawings before assemblies and parts: a drawing retains its referenced model.
  paths.Sort((a,b)=>CloseRank(a).CompareTo(CloseRank(b)));
  foreach(string p in paths){IModelDoc2 match=null;foreach(var ob in(object[])(sw.GetDocuments()??new object[0])){var d=(IModelDoc2)ob;if(!string.IsNullOrEmpty(d.GetPathName())&&string.Equals(Path.GetFullPath(d.GetPathName()),p,StringComparison.OrdinalIgnoreCase))match=d;}var query=sw.GetOpenDocumentByName(p)as IModelDoc2;if(match==null&&query==null)continue;if(match==null||query==null||match.GetSaveFlag()||query.GetSaveFlag())throw new Exception("Exact document query/enumeration mismatch");sw.CloseDoc(p);foreach(var ob in(object[])(sw.GetDocuments()??new object[0])){var d=(IModelDoc2)ob;if(!string.IsNullOrEmpty(d.GetPathName())&&string.Equals(Path.GetFullPath(d.GetPathName()),p,StringComparison.OrdinalIgnoreCase))throw new Exception("Document remained open");}}
 }
 static int CloseRank(string path){return path.EndsWith(".SLDDRW",StringComparison.OrdinalIgnoreCase)?0:path.EndsWith(".SLDASM",StringComparison.OrdinalIgnoreCase)?1:2;}
 public static void ExitEmpty(object app){var sw=(ISldWorks)app;if(((object[])(sw.GetDocuments()??new object[0])).Length!=0)throw new Exception("Cannot exit session with documents");sw.ExitApp();}
}
