pipeline {
  agent any

  options {
    timestamps()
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
            bash -c "pip install -q --user -r requirements.txt pytest pytest-cov && \
              PYTHONPATH=src:. python3 -m pytest tests/ \
                --ignore=tests/integration --ignore=tests/e2e \
                --cov=order_agent --cov=server \
                --cov-branch \
                --cov-report=term-missing \
                --cov-report=html:htmlcov \
                --junitxml=junit-unit.xml -v --tb=short"
        '''
      }
      post {
        always {
          junit testResults: 'junit-unit.xml', allowEmptyResults: false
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
            bash -c "pip install -q --user -r requirements.txt pytest && \
              PYTHONPATH=src:. python3 -m pytest tests/integration/ \
                --junitxml=junit-integration.xml -v --tb=short"
        '''
      }
      post {
        always {
          junit testResults: 'junit-integration.xml', allowEmptyResults: false
        }
      }
    }

    stage('E2E Test') {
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
            bash -c "pip install -q --user -r requirements.txt pytest && \
              PYTHONPATH=src:. python3 -m pytest tests/e2e/ \
                --junitxml=junit-e2e.xml -v --tb=short"
        '''
      }
      post {
        always {
          junit testResults: 'junit-e2e.xml', allowEmptyResults: false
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
