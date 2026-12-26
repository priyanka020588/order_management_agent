pipeline {
  agent any

  triggers {
    githubPush()
  }

  options {
    timestamps()
  }

  stages {
    stage('Checkout') {
      when {
        branch 'master'
      }
      steps {
        checkout scm
        script {
          env.IMAGE_TAG = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
          echo "IMAGE_TAG=${env.IMAGE_TAG}"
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
          if [ ! -f .env ]; then
            cp config/.env.example .env
          fi
          IMAGE_TAG=$(git rev-parse --short HEAD)
          export IMAGE_TAG
          docker compose -f docker-compose.yml build flask mcp
        '''
      }
    }

    stage('Test') {
      when {
        branch 'master'
      }
      steps {
        sh '''
          set -e
          if find tests -name 'test_*.py' -o -name '*_test.py' 2>/dev/null | grep -q .; then
            docker run --rm \
              -v "$PWD":/app -w /app \
              python:3.12-slim \
              bash -c "pip install -q -r requirements.txt pytest && PYTHONPATH=src pytest tests/ -q"
          else
            echo "No tests in tests/; skipping"
          fi
        '''
      }
    }

    stage('Verify') {
      when {
        branch 'master'
      }
      steps {
        sh '''
          set -e
          IMAGE_TAG=$(git rev-parse --short HEAD)
          docker image inspect "order-agent:${IMAGE_TAG}"
          docker image ls "order-agent:${IMAGE_TAG}"
        '''
      }
    }
  }

  post {
    success {
      echo "SUCCESS: order-agent:${env.IMAGE_TAG} built and verified"
    }
    failure {
      echo "FAILURE: pipeline failed for IMAGE_TAG=${env.IMAGE_TAG}"
    }
    always {
      echo "Finished ${env.JOB_NAME} #${env.BUILD_NUMBER} result=${currentBuild.currentResult}"
    }
  }
}
