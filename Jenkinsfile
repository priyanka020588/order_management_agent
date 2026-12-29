pipeline {
  agent any

  options {
    timestamps()
  }

  parameters {
    booleanParam(
      name: 'HEADED',
      defaultValue: false,
      description: 'Run Playwright E2E headed (HEADED=1). Default is headless.'
    )
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script {
          env.IMAGE_TAG = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
          echo "BRANCH_NAME=${env.BRANCH_NAME} IMAGE_TAG=${env.IMAGE_TAG}"
        }
      }
    }

    stage('Build') {
      when {
        branch 'master'
      }
      steps {
        sh '''
          set -e
          IMAGE_TAG=$(git rev-parse --short HEAD)
          docker build -t "order-agent:${IMAGE_TAG}" -t order-agent:latest -f Dockerfile .
        '''
      }
    }

    stage('Unit Test') {
      steps {
        sh '''
          set -e
          docker run --rm \
            --volumes-from order-agent-jenkins \
            -u "$(id -u):$(id -g)" \
            -e HOME=/tmp \
            -e PYTHONUSERBASE=/tmp/py \
            -e PATH="/tmp/py/bin:/usr/local/bin:/usr/bin:/bin" \
            -w "$PWD" \
            python:3.12-slim \
            bash -c "pip install -q --user -r requirements.txt pytest pytest-cov pytest-html && \
              PYTHONPATH=src:. python3 -m pytest tests/ \
                --ignore=tests/integration --ignore=tests/e2e \
                --cov=order_agent --cov=server \
                --cov-branch \
                --cov-report=term-missing \
                --cov-report=html:htmlcov \
                --junitxml=junit-unit.xml \
                --html=report-unit.html --self-contained-html \
                -v --tb=short"
        '''
      }
      post {
        always {
          junit testResults: 'junit-unit.xml', allowEmptyResults: false
          archiveArtifacts artifacts: 'report-unit.html', fingerprint: true, allowEmptyArchive: false
        }
      }
    }

    stage('Integration Test') {
      steps {
        sh '''
          set -e
          docker run --rm \
            --volumes-from order-agent-jenkins \
            -u "$(id -u):$(id -g)" \
            -e HOME=/tmp \
            -e PYTHONUSERBASE=/tmp/py \
            -e PATH="/tmp/py/bin:/usr/local/bin:/usr/bin:/bin" \
            -w "$PWD" \
            python:3.12-slim \
            bash -c "pip install -q --user -r requirements.txt pytest pytest-html && \
              PYTHONPATH=src:. python3 -m pytest tests/integration/ \
                --junitxml=junit-integration.xml \
                --html=report-integration.html --self-contained-html \
                -v --tb=short"
        '''
      }
      post {
        always {
          junit testResults: 'junit-integration.xml', allowEmptyResults: false
          archiveArtifacts artifacts: 'report-integration.html', fingerprint: true, allowEmptyArchive: false
        }
      }
    }

    stage('E2E Test') {
      steps {
        withCredentials([string(credentialsId: 'cursor-api-key', variable: 'CURSOR_API_KEY_CRED')]) {
          sh '''
            set -e
            if [ -z "${CURSOR_API_KEY_CRED:-}" ]; then
              echo "cursor-api-key credential is empty after withCredentials" >&2
              exit 1
            fi
            docker run --rm \
              --volumes-from order-agent-jenkins \
              -u "$(id -u):$(id -g)" \
              -e HOME=/tmp \
              -e PYTHONUSERBASE=/tmp/py \
              -e PATH="/tmp/py/bin:/usr/local/bin:/usr/bin:/bin" \
              -e HEADED="${HEADED:-false}" \
              -e CURSOR_API_KEY="$CURSOR_API_KEY_CRED" \
              -e CI=1 \
              -e PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 \
              -w "$PWD" \
              mcr.microsoft.com/playwright/python:v1.49.0-jammy \
              bash -c "pip install -q --user -r requirements.txt pytest pytest-html && \
                PYTHONPATH=src:. python3 -m pytest tests/e2e/ \
                  --junitxml=junit-e2e.xml \
                  -v --tb=short"
          '''
        }
      }
      post {
        always {
          junit testResults: 'junit-e2e.xml', allowEmptyResults: true
          archiveArtifacts artifacts: 'tests/e2e/playwright-report/**,tests/e2e/videos/**,junit-e2e.xml', fingerprint: true, allowEmptyArchive: true
        }
      }
    }

    stage('Verify') {
      steps {
        script {
          if (env.BRANCH_NAME == 'master') {
            sh '''
              set -e
              IMAGE_TAG=$(git rev-parse --short HEAD)
              docker image inspect "order-agent:${IMAGE_TAG}"
              docker image ls "order-agent:${IMAGE_TAG}"
            '''
          } else {
            echo "Skipping image inspect/tag verify on branch ${env.BRANCH_NAME}"
          }
        }
      }
    }
  }

  post {
    success {
      echo "SUCCESS: branch=${env.BRANCH_NAME} order-agent:${env.IMAGE_TAG}"
    }
    failure {
      echo "FAILURE: branch=${env.BRANCH_NAME} IMAGE_TAG=${env.IMAGE_TAG}"
    }
    always {
      sh '''
        set +e
        mkdir -p test-report
        cp -f report-unit.html report-integration.html test-report/ 2>/dev/null || true
        mkdir -p test-report/playwright-report test-report/videos
        cp -f junit-e2e.xml test-report/ 2>/dev/null || true
        cp -R tests/e2e/playwright-report/. test-report/playwright-report/ 2>/dev/null || true
        cp -R tests/e2e/videos/. test-report/videos/ 2>/dev/null || true
        python3 - <<'PY'
import html
import xml.etree.ElementTree as ET
from pathlib import Path

def counts(junit_path: str):
    path = Path(junit_path)
    if not path.is_file():
        return {"present": False, "total": 0, "passed": 0, "failed": 0}
    root = ET.parse(path).getroot()
    suites = root.findall(".//testsuite") if root.tag == "testsuites" else [root]
    total = failures = errors = skipped = 0
    for suite in suites:
        total += int(suite.get("tests", 0))
        failures += int(suite.get("failures", 0))
        errors += int(suite.get("errors", 0))
        skipped += int(suite.get("skipped", 0))
    failed = failures + errors
    passed = max(total - failed - skipped, 0)
    return {"present": True, "total": total, "passed": passed, "failed": failed}

stages = [
    ("Unit Test", "tests/ (unit)", counts("junit-unit.xml"), "report-unit.html"),
    (
        "Integration Test",
        "tests/integration/",
        counts("junit-integration.xml"),
        "report-integration.html",
    ),
    (
        "E2E Test",
        "tests/e2e/",
        counts("junit-e2e.xml"),
        "playwright-report/index.html",
    ),
]

def row(stage, path, stats, report_name):
    if not stats["present"]:
        return f"""<tr>
  <td>{html.escape(stage)}</td>
  <td>{html.escape(path)}</td>
  <td colspan="3"><em>JUnit report not found (stage may have failed early)</em></td>
  <td>—</td>
</tr>"""
    detail = (
        f'<a href="{html.escape(report_name)}">Open HTML report</a>'
        if Path("test-report", report_name).is_file()
        else html.escape(report_name + " (missing)")
    )
    return f"""<tr>
  <td>{html.escape(stage)}</td>
  <td><code>{html.escape(path)}</code></td>
  <td>{stats["total"]}</td>
  <td>{stats["passed"]}</td>
  <td>{stats["failed"]}</td>
  <td>{detail}</td>
</tr>"""

body_rows = "\\n".join(row(*item) for item in stages)
video_links = []
videos_dir = Path("test-report/videos")
if videos_dir.is_dir():
    for video in sorted(list(videos_dir.glob("*.mp4")) + list(videos_dir.glob("*.webm"))):
        href = html.escape(video.name)
        if video.suffix.lower() == ".mp4":
            video_links.append(
                f'<li><video controls width="640" src="videos/{href}"></video>'
                f'<br><a href="videos/{href}">{href}</a></li>'
            )
        else:
            video_links.append(
                f'<li><a href="videos/{href}">{href}</a></li>'
            )
e2e_videos = (
    "<ul>" + "".join(video_links) + "</ul>"
    if video_links
    else "<p><em>No E2E videos found.</em></p>"
)
pw_report = (
    '<p><a href="playwright-report/index.html">Playwright HTML report</a></p>'
    if Path("test-report/playwright-report/index.html").is_file()
    else "<p><em>Playwright HTML report not found.</em></p>"
)
page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Test Report</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 2rem; color: #111; }}
    h1 {{ margin-bottom: 0.25rem; }}
    p.lead {{ color: #444; margin-top: 0; }}
    table {{ border-collapse: collapse; width: 100%; max-width: 960px; margin-top: 1rem; }}
    th, td {{ border: 1px solid #ccd; padding: 0.6rem 0.75rem; text-align: left; }}
    th {{ background: #f4f6fa; }}
    tr:nth-child(even) td {{ background: #fafbfc; }}
    .failed {{ color: #b42318; font-weight: 600; }}
    .passed {{ color: #067647; font-weight: 600; }}
  </style>
</head>
<body>
  <h1>Test Report</h1>
  <p class="lead">Consolidated unit, integration, and E2E results for this build.</p>
  <table>
    <thead>
      <tr>
        <th>Stage</th>
        <th>Test path</th>
        <th>Total</th>
        <th>Passed</th>
        <th>Failed</th>
        <th>Detail report</th>
      </tr>
    </thead>
    <tbody>
{body_rows}
    </tbody>
  </table>
  <h2>E2E Playwright</h2>
  {pw_report}
  <p>Recorded videos:</p>
  {e2e_videos}
</body>
</html>
"""

out_dir = Path("test-report")
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "test-report-index.html").write_text(page, encoding="utf-8")
Path("test-report-index.html").write_text(page, encoding="utf-8")
PY
      '''
      archiveArtifacts artifacts: 'test-report/**,test-report-index.html', fingerprint: true, allowEmptyArchive: true
      publishHTML(target: [
        allowMissing: true,
        alwaysLinkToLastBuild: true,
        keepAll: true,
        reportDir: 'test-report',
        reportFiles: 'test-report-index.html',
        reportName: 'Test Report'
      ])
      publishHTML(target: [
        allowMissing: false,
        alwaysLinkToLastBuild: true,
        keepAll: true,
        reportDir: 'htmlcov',
        reportFiles: 'index.html',
        reportName: 'Coverage Report'
      ])
      echo "Finished ${env.JOB_NAME} #${env.BUILD_NUMBER} result=${currentBuild.currentResult}"
    }
  }
}
