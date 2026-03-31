import csv
from github import Github
from datetime import datetime, timedelta
import pandas as pd

# --- Configuration ---
# Replace with your GitHub Personal Access Token
GITHUB_TOKEN = "YOUR_GITHUB_TOKEN_HERE"
ORG_NAME = "siemens"  # Example organization
DAYS_OFFSET = 30      # Look back period for commits

def analyze_organization(org_name):
    g = Github(GITHUB_TOKEN)
    
    try:
        org = g.get_organization(org_name)
    except Exception as e:
        print(f"Error: Could not find organization '{org_name}'. {e}")
        return

    since = datetime.now() - timedelta(days=DAYS_OFFSET)
    repo_data = []
    contributor_stats = {}

    print(f"🚀 Starting analysis for: {org_name}")

    for repo in org.get_repos(type="public"):
        print(f"  Analyzing {repo.name}...")
        
        # 1. Basic Metrics
        stars = repo.stargazers_count
        forks = repo.forks_count
        issues = repo.open_issues_count
        
        # 2. Commit Activity (Last 30 Days)
        try:
            commits = repo.get_commits(since=since)
            recent_commit_count = commits.totalCount
            
            # 3. Contributor Activity
            for commit in commits:
                author = commit.author.login if commit.author else "Unknown"
                contributor_stats[author] = contributor_stats.get(author, 0) + 1
        except Exception:
            recent_commit_count = 0

        repo_data.append({
            "Repository": repo.name,
            "Stars": stars,
            "Forks": forks,
            "Open Issues": issues,
            "Commits (Last 30d)": recent_commit_count,
            "Language": repo.language
        })

    # Export Repo Summary to CSV
    df_repos = pd.DataFrame(repo_data)
    df_repos.to_csv(f"{org_name}_repo_summary.csv", index=False)

    # Export Contributor Activity to CSV
    df_contribs = pd.DataFrame(list(contributor_stats.items()), columns=['Username', 'Commits'])
    df_contribs = df_contribs.sort_values(by="Commits", ascending=False)
    df_contribs.to_csv(f"{org_name}_contributor_activity.csv", index=False)

    print(f"\n✅ Analysis Complete!")
    print(f"Reports generated: {org_name}_repo_summary.csv and {org_name}_contributor_activity.csv")

if __name__ == "__main__":
    analyze_organization(ORG_NAME)