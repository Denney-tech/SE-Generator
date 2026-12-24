using System;
using System.IO;
using System.Runtime.CompilerServices;

namespace SEGenerator
{
    public static class Program
    {
        public static int Main(string[] args)
        {
            string bin64 = Path.Combine(Paths.GameDir, "Bin64");
            if (!File.Exists(Path.Combine(bin64, "Sandbox.Game.dll")))
            {
                Console.Error.WriteLine("Space Engineers isn't at " + Paths.GameDir + " (set SE_GAME_DIR)");
                return 2;
            }
            SEOffline.Engine.ResolveGameAssemblies(bin64);
            int code = Run(args);                 // in a method of its own: the JIT needs the game's assemblies for it
            Environment.Exit(code);               // the game's entity thread is a foreground thread
            return code;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        static int Run(string[] args)
        {
            try
            {
                return Cli.Run(args);
            }
            catch (UserError e)
            {
                Console.Error.WriteLine("error: " + e.Message);
                return 1;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("FAILED: " + e);
                return 1;
            }
        }
    }

    /// <summary>Something the user can put right; its message is all they need.</summary>
    public class UserError : Exception
    {
        public UserError(string message) : base(message) { }
    }
}
