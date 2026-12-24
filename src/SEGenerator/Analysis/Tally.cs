using System.Collections.Generic;
using System.Linq;

namespace SEGenerator.Analysis
{
    /// <summary>Votes: a sum per choice. Of equal choices the first one voted for leads.</summary>
    public sealed class Tally<T>
    {
        readonly List<T> m_order = new List<T>();
        readonly Dictionary<T, double> m_sums = new Dictionary<T, double>();

        public void Add(T choice, double votes = 1)
        {
            if (!m_sums.ContainsKey(choice))
                m_order.Add(choice);
            m_sums[choice] = this[choice] + votes;
        }

        public double this[T choice] => m_sums.TryGetValue(choice, out var v) ? v : 0;
        public bool Has(T choice) => m_sums.ContainsKey(choice);
        public int Count => m_order.Count;
        public double Total => m_sums.Values.Sum();

        /// <summary>The choices, the strongest first.</summary>
        public IEnumerable<KeyValuePair<T, double>> Ranked => m_order.OrderByDescending(c => m_sums[c]).Select(c => new KeyValuePair<T, double>(c, m_sums[c]));

        /// <summary>The strongest choice (there must be one).</summary>
        public T Best => Ranked.First().Key;

        public Tally<T> Where(System.Func<T, bool> keep)
        {
            var some = new Tally<T>();
            foreach (var c in m_order.Where(keep))
                some.Add(c, m_sums[c]);
            return some;
        }
    }
}
