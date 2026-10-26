using System;
using System.IO;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.PlottingServices;
using Autodesk.AutoCAD.Runtime;
using Application = Autodesk.AutoCAD.ApplicationServices.Core.Application;

public static class NativeCadPublisher
{
    [CommandMethod("SCAFFOLDPLOTMEDIA", CommandFlags.Session)]
    public static void ReadPlotMedia()
    {
        var editor = Application.DocumentManager.MdiActiveDocument.Editor;
        const string device = "AutoCAD PDF (High Quality Print).pc3";
        using (var settings = new PlotSettings(false))
        {
            var validator = PlotSettingsValidator.Current;
            validator.SetPlotConfigurationName(settings, device, null);
            validator.RefreshLists(settings);
            editor.WriteMessage("\nSCAFFOLD_PLOT_DEVICE=" + device + "\n");
            foreach (string media in validator.GetCanonicalMediaNameList(settings))
                editor.WriteMessage("\nSCAFFOLD_PLOT_MEDIA=" + media + "\n");
        }
        editor.WriteMessage("\nSCAFFOLD_PLOT_MEDIA_QUERY_COMPLETED\n");
    }

    [CommandMethod("SCAFFOLDPUBLISH", CommandFlags.Session)]
    public static void Publish()
    {
        var editor = Application.DocumentManager.MdiActiveDocument.Editor;
        var prompt = new PromptStringOptions("\nBound DSD path: ") { AllowSpaces = true };
        var input = editor.GetString(prompt);
        if (input.Status != PromptStatus.OK) throw new InvalidOperationException("Missing DSD path");
        var path = Path.GetFullPath(input.StringResult);
        if (!File.Exists(path) || Path.GetExtension(path) != ".dsd")
            throw new InvalidOperationException("Require existing bound DSD");
        using (var data = new DsdData())
        {
            data.ReadDsd(path);
            using (var config = PlotConfigManager.SetCurrentConfig("AutoCAD PDF (High Quality Print).pc3"))
            {
                Application.Publisher.PublishExecute(data, config);
            }
        }
        editor.WriteMessage("\nSCAFFOLD_NATIVE_PUBLISH_COMPLETED\n");
    }
}
