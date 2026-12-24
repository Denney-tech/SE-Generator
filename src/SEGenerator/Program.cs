using System;
using System.IO;
using SEOffline;

namespace SEGenerator
{
    public static class Program
    {
        // the commands stand in another class: the JIT meets the game's types only once Headless has made them loadable
        public static int Main(string[] args) => Headless.Run(() =>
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
        }, Path.Combine(Paths.GameDir, "Bin64"));
    }

    /// <summary>Something the user can put right; its message is all they need.</summary>
    public class UserError : Exception
    {
        public UserError(string message) : base(message) { }
    }
}
