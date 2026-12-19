#!/usr/bin/env node
/**
 * GitHub profile dashboard generator.
 * Data is fetched from GitHub's public REST API and GraphQL contribution calendar.
 * No third-party stats service, fabricated rankings, or hard-coded metrics.
 */
const USER = process.env.GITHUB_REPOSITORY_OWNER || "s-inbarasan";
const API = "https://api.github.com";
const token = process.env.GH_TOKEN || process.env.GITHUB_TOKEN || "";
const headers = {
  "Accept": "application/vnd.github+json",
  "X-GitHub-Api-Version": "2022-11-28",
  ...(token ? { Authorization: `Bearer ${token}` } : {}),
};

async function request(url, options = {}) {
  const response = await fetch(url, { ...options, headers: { ...headers, ...(options.headers || {}) } });
  if (!response.ok) throw new Error(`GitHub API ${response.status}: ${url}`);
  return response.json();
}
async function getAllRepos() {
  const all = [];
  for (let page = 1; page <= 10; page++) {
    const batch = await request(`${API}/users/${USER}/repos?type=owner&per_page=100&page=${page}&sort=updated`);
    all.push(...batch);
    if (batch.length < 100) break;
  }
  return all;
}
async function getLanguages(repos) {
  const totals = new Map();
  // Limit concurrency to avoid rate-limit spikes.
  for (let i = 0; i < repos.length; i += 5) {
    await Promise.all(repos.slice(i, i + 5).map(async repo => {
      try {
        const languages = await request(repo.languages_url);
        for (const [name, bytes] of Object.entries(languages)) totals.set(name, (totals.get(name) || 0) + bytes);
      } catch (error) {
        console.warn(`Skipping language data for ${repo.full_name}: ${error.message}`);
      }
    }));
  }
  const sorted = [...totals.entries()].sort((a, b) => b[1] - a[1]);
  const total = sorted.reduce((sum, [, bytes]) => sum + bytes, 0);
  return sorted.slice(0, 5).map(([name, bytes]) => ({ name, bytes, pct: total ? bytes / total * 100 : 0 }));
}
async function getContributions() {
  const to = new Date();
  const from = new Date(to.getTime() - 364 * 86400000);
  const iso = date => date.toISOString().replace(/\.\d{3}Z$/, "Z");
  const query = `query($login:String!,$from:DateTime!,$to:DateTime!){
    user(login:$login){
      contributionsCollection(from:$from,to:$to){
        totalContributions
        contributionCalendar{
          totalContributions
          weeks{ contributionDays{ date contributionCount } }
        }
      }
    }
  }`;
  const data = await request("https://api.github.com/graphql", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables: { login: USER, from: iso(from), to: iso(to) } }),
  });
  if (data.errors?.length || !data.data?.user) throw new Error(data.errors?.[0]?.message || "Contribution calendar unavailable");
  const calendar = data.data.user.contributionsCollection.contributionCalendar;
  const days = calendar.weeks.flatMap(week => week.contributionDays);
  let currentStreak = 0, longestStreak = 0, run = 0;
  const today = new Date().toISOString().slice(0, 10);
  const reversed = [...days].reverse();
  for (const day of reversed) {
    if (day.contributionCount > 0) run++;
    else if (day.date !== today) break;
    else break;
  }
  currentStreak = run;
  run = 0;
  for (const day of days) {
    run = day.contributionCount > 0 ? run + 1 : 0;
    longestStreak = Math.max(longestStreak, run);
  }
  const months = new Map();
  let bestDay = null;
  for (const day of days) {
    const month = day.date.slice(0, 7);
    months.set(month, (months.get(month) || 0) + day.contributionCount);
    if (!bestDay || day.contributionCount > bestDay.count) bestDay = { date: day.date, count: day.contributionCount };
  }
  const bestMonth = [...months.entries()].sort((a,b) => b[1]-a[1])[0];
  return {
    total: calendar.totalContributions,
    currentStreak,
    longestStreak,
    bestMonth: bestMonth ? { date: bestMonth[0], count: bestMonth[1] } : null,
    bestDay,
    days,
  };
}
const esc = value => String(value).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&apos;" }[c]));
const compact = n => new Intl.NumberFormat("en", { notation: n >= 1000 ? "compact" : "standard", maximumFractionDigits: 1 }).format(n);
const monthLabel = value => value ? new Date(value + "-02T00:00:00Z").toLocaleDateString("en", { month: "long", timeZone: "UTC" }) : "—";
const dateLabel = value => value ? new Date(value + "T00:00:00Z").toLocaleDateString("en", { day:"numeric", month:"short", timeZone:"UTC" }) : "—";
function buildSvg(stats) {
  const W = 960, pad = 34;
  const colors = ["#C8FF45", "#FF4FA3", "#BFA5FF", "#FF7138", "#48B8FF"];
  const langs = stats.languages;
  const langTotal = langs.reduce((s, l) => s + l.pct, 0);
  let x = pad;
  const bar = langs.map((lang, i) => {
    const width = 892 * (lang.pct / (langTotal || 1));
    const rect = `<rect x="${x.toFixed(2)}" y="0" width="${Math.max(0,width).toFixed(2)}" height="12" fill="${colors[i]}"/>`;
    x += width;
    return rect;
  }).join("");
  const langLegend = langs.map((lang, i) => {
    const col = i % 3, row = Math.floor(i / 3), lx = pad + col * 294, ly = 0 + row * 25;
    return `<circle cx="${lx}" cy="${ly}" r="5" fill="${colors[i]}"/><text class="legend" x="${lx+13}" y="${ly+4}">${esc(lang.name)}</text><text class="muted small" x="${lx+250}" y="${ly+4}" text-anchor="end">${lang.pct.toFixed(1)}%</text>`;
  }).join("");
  const days = stats.contributions?.days || [];
  const cell = 10, gap = 4, gridX = pad, gridY = 0;
  const max = Math.max(1, ...days.map(d => d.contributionCount));
  const heat = days.map((day, i) => {
    const level = day.contributionCount === 0 ? 0 : Math.min(4, Math.ceil(day.contributionCount / max * 4));
    const fill = ["#18231B","#244B2C","#2F813D","#43B94F","#74E36B"][level];
    return `<rect x="${gridX + Math.floor(i/7)*(cell+gap)}" y="${gridY + (i%7)*(cell+gap)}" width="${cell}" height="${cell}" rx="2.5" fill="${fill}"><title>${esc(day.date)} · ${day.contributionCount} contributions</title></rect>`;
  }).join("");
  const month = stats.contributions?.bestMonth;
  const bestDay = stats.contributions?.bestDay;
  const c = stats.contributions;
  const stat = (x, y, label, value, accent, sub) => `<g><rect x="${x}" y="${y}" width="432" height="142" rx="20" fill="#111613" stroke="#28332B"/><rect x="${x}" y="${y}" width="4" height="142" rx="2" fill="${accent}"/><text class="label" x="${x+22}" y="${y+30}">${esc(label)}</text><text class="metric" x="${x+22}" y="${y+91}">${esc(value)}</text><text class="sub" x="${x+22}" y="${y+119}">${esc(sub)}</text></g>`;
  const repoCount = stats.profile.public_repos ?? 0;
  const totalStars = stats.repos.reduce((sum,r)=>sum+r.stargazers_count,0);
  const forks = stats.repos.reduce((sum,r)=>sum+r.forks_count,0);
  const topRepo = [...stats.repos].sort((a,b)=>b.stargazers_count-a.stargazers_count)[0];
  const grid = days.length ? heat : '<text class="muted" x="34" y="28">Contribution calendar unavailable — check GH_TOKEN permissions.</text>';
  const languageText = langs.length ? langLegend : '<text class="muted" x="34" y="18">No public language data available.</text>';
  const date = new Date().toISOString().replace("T"," ").slice(0,16) + " UTC";
  return `<svg xmlns="http://www.w3.org/2000/svg" width="960" height="1050" viewBox="0 0 960 1050" role="img" aria-labelledby="title desc">
<title id="title">GitHub Wrapped — ${esc(USER)}</title><desc id="desc">Live GitHub profile dashboard with repository metrics, contribution streak, language distribution and activity heatmap.</desc>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0C100E"/><stop offset="1" stop-color="#080A09"/></linearGradient><linearGradient id="lime" x1="0" x2="1"><stop stop-color="#D7FF5B"/><stop offset="1" stop-color="#A9F53B"/></linearGradient><linearGradient id="pink" x1="0" x2="1"><stop stop-color="#FF54AD"/><stop offset="1" stop-color="#E93691"/></linearGradient></defs>
<style>
text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.kicker{font-size:13px;font-weight:700;letter-spacing:2.5px;fill:#A3B0A7}
.name{font-size:46px;font-weight:850;letter-spacing:-1.8px;fill:#F4F7F4}
.handle{font-size:17px;font-weight:550;fill:#AEB9B1}
.label{font-size:12px;font-weight:750;letter-spacing:1.8px;fill:#AAB6AD}
.metric{font-size:48px;font-weight:850;letter-spacing:-1.8px;fill:#F4F7F4}
.sub{font-size:13px;fill:#89968D}
.section{font-size:14px;font-weight:800;letter-spacing:2px;fill:#F1F5F1}
.legend{font-size:13px;font-weight:650;fill:#DCE5DE}
.small{font-size:12px}
.muted{font-size:13px;fill:#829087}
</style>
<rect width="960" height="1050" rx="28" fill="url(#bg)"/><rect x="1" y="1" width="958" height="1048" rx="27" fill="none" stroke="#26312A"/>
<rect x="34" y="32" width="5" height="52" rx="2.5" fill="#C8FF45"/>
<text class="kicker" x="54" y="47">GITHUB WRAPPED / 2026</text><text class="name" x="54" y="99">INBARASAN</text><text class="handle" x="56" y="126">@${esc(USER)} · ELECTRONICS &amp; COMMUNICATION ENGINEERING</text>
<rect x="780" y="40" width="146" height="34" rx="17" fill="#17251A" stroke="#36583A"/><circle cx="798" cy="57" r="4" fill="#8DEB6B"/><text x="811" y="61" font-size="11" font-weight="700" fill="#B8EBAE" letter-spacing="1">LIVE DATA</text>
<text class="section" x="34" y="178">THE YEAR IN NUMBERS</text>
${stat(34,198,"CONTRIBUTIONS · LAST 365 DAYS",c ? compact(c.total) : "—","#C8FF45","Commits, PRs, issues and reviews")}
${stat(494,198,"CURRENT STREAK",c ? String(c.currentStreak) : "—","#FF4FA3","Consecutive active days")}
${stat(34,358,"BEST MONTH",month ? monthLabel(month.date) : "—","#BFA5FF",month ? `${month.count.toLocaleString()} contributions` : "Calendar data unavailable")}
${stat(494,358,"BEST DAY",bestDay ? dateLabel(bestDay.date) : "—","#FF7138",bestDay ? `${bestDay.count.toLocaleString()} contributions` : "Calendar data unavailable")}
<text class="section" x="34" y="554">REPOSITORY FOOTPRINT</text>
<g><rect x="34" y="574" width="892" height="104" rx="18" fill="#111613" stroke="#28332B"/>
<text class="label" x="58" y="607">PUBLIC REPOS</text><text class="metric" x="58" y="652" font-size="34">${repoCount}</text>
<text class="label" x="278" y="607">STARS EARNED</text><text class="metric" x="278" y="652" font-size="34">${totalStars}</text>
<text class="label" x="498" y="607">FORKS</text><text class="metric" x="498" y="652" font-size="34">${forks}</text>
<text class="label" x="718" y="607">FOLLOWERS</text><text class="metric" x="718" y="652" font-size="34">${stats.profile.followers}</text></g>
<text class="section" x="34" y="724">LANGUAGE MIX</text>
<g transform="translate(0 744)"><rect x="34" y="0" width="892" height="12" rx="6" fill="#202A23"/><clipPath id="langClip"><rect x="34" y="0" width="892" height="12" rx="6"/></clipPath><g clip-path="url(#langClip)">${bar}</g></g>
<g transform="translate(0 785)">${languageText}</g>
<text class="section" x="34" y="866">CONTRIBUTION ACTIVITY · 365 DAYS</text>
<g transform="translate(0 884)">${grid}</g>
<text class="muted small" x="34" y="1005">Source: GitHub public profile &amp; contribution calendar</text>
<text class="muted small" x="926" y="1005" text-anchor="end">UPDATED ${esc(date)}</text>
<line x1="34" y1="1022" x2="926" y2="1022" stroke="#26312A"/><text x="34" y="1040" font-size="11" fill="#65736A" letter-spacing="1.2">NO RANKINGS. NO GUESSES. JUST THE WORK.</text><text x="926" y="1040" text-anchor="end" font-size="11" fill="#65736A">github.com/${esc(USER)}</text>
</svg>`;
}
async function main() {
  const [profile, repos] = await Promise.all([
    request(`${API}/users/${USER}`),
    getAllRepos(),
  ]);
  const ownRepos = repos.filter(repo => !repo.fork);
  const [languages, contributions] = await Promise.all([
    getLanguages(ownRepos),
    getContributions().catch(error => { console.warn("Contribution calendar unavailable:", error.message); return null; }),
  ]);
  const stats = { profile, repos: ownRepos, languages, contributions };
  const svg = buildSvg(stats);
  await import("node:fs/promises").then(fs => fs.writeFile("images/github-wrapped.svg", svg));
  const json = {
    generatedAt: new Date().toISOString(),
    username: USER,
    profile: { publicRepos: profile.public_repos, followers: profile.followers, following: profile.following },
    repositories: { total: ownRepos.length, stars: ownRepos.reduce((s,r)=>s+r.stargazers_count,0), forks: ownRepos.reduce((s,r)=>s+r.forks_count,0) },
    languages,
    contributions: contributions ? {
      total: contributions.total, currentStreak: contributions.currentStreak,
      longestStreak: contributions.longestStreak, bestMonth: contributions.bestMonth,
      bestDay: contributions.bestDay,
    } : null,
  };
  await import("node:fs/promises").then(fs => fs.writeFile("images/profile-stats.json", JSON.stringify(json, null, 2) + "\n"));
  console.log(`Generated dashboard for ${USER}: ${ownRepos.length} repos, ${languages.length} languages, ${contributions?.total ?? "no"} contributions.`);
}
main().catch(error => { console.error(error); process.exitCode = 1; });
