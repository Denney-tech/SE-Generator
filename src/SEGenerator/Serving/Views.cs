using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using SEGenerator.Blueprints;
using SEGenerator.Building;

namespace SEGenerator.Serving
{
    /// <summary>What the viewer asks for to show a design: the designs there are, their blocks as the game draws them, models, textures and screens.</summary>
    static class Views
    {
        public static void Add(Server server)
        {
            server.On("/api/sources", a => Answer.Json(Sources.All()));
            server.On("/api/scene", a => new Answer { Body = Drawing.Of(a.Source) }, inGame: true);
            server.On("/api/analysis", a => new Answer { Body = Findings.Of(a.Source, a["fresh"] != "") }, inGame: true);
            server.On("/api/meshes", a => new Answer { Body = Meshes.Of(a["keys"].Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries), a.Number("lod", 0)), Type = "application/octet-stream" }, inGame: true);
            server.On("/api/texture", a => Picture(Textures.Png(a["path"], a.Number("size", 512))));
            server.On("/api/sky", a => Picture(Textures.Sky(a.Number("face", 0), a.Number("size", 1024))));
            server.On("/api/screen", a => Picture(Screens.Png(a["id"])));
            server.On("/api/paint-shader", a => PaintShader.Text is string text ? new Answer { Body = System.Text.Encoding.UTF8.GetBytes(text), Type = "text/plain; charset=utf-8" } : Answer.None);
            server.On("/api/blueprint-file", a => new Answer { File = Sources.AsBlueprint(a.Source), Type = "application/xml", SaveAs = Sources.Named(a["name"], "blueprint") + ".sbc" }, inGame: true);
            server.On("/api/save", a => Sources.Save(a.Text("src"), a.Text("name"), a.Flag("overwrite")), inGame: true);
            server.On("/api/upload", Sources.Take, inGame: true);
        }

        static Answer Picture(string file) => file == null ? Answer.None : new Answer { File = file, Type = "image/png", Keeps = true };
    }
}
