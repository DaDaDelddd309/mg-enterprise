// Jenkinsfile for MG CI Gateway
// File: Jenkinsfile

pipeline {
    agent {
        docker {
            image 'python:3.12-slim'
            args '-u root'
        }
    }

    environment {
        PYTHONUNBUFFERED = '1'
        NO_COLOR = '1'
        MG_SLACK_WEBHOOK_URL = credentials('mg-slack-webhook')
        MG_DINGTALK_WEBHOOK_URL = credentials('mg-dingtalk-webhook')
    }

    options {
        timeout(time: 30, unit: 'MINUTES')
        ansiColor('xterm')
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '30'))
    }

    triggers {
        pollSCM('H/15 * * * *')  // 每 15 分钟检查
        // 或 cron: cron('0 3 * * *')  // 每天 3 点
    }

    stages {
        stage('Setup') {
            steps {
                sh 'pip install --upgrade pip'
                sh 'pip install pytest httpx'
            }
        }

        stage('CI Gateway') {
            steps {
                sh '''
                    python scripts/ci_gate.py --min-score 80
                    EXIT=$?
                    if [ $EXIT -ne 0 ]; then
                        echo "CI failed, sending notification"
                        python scripts/notify.py --platform all --output outputs/qa_r3/ci_gate.json || true
                    fi
                    exit $EXIT
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'outputs/qa_r3/ci_gate.json,outputs/qa_r3/w9_*.json',
                                     fingerprint: true,
                                     allowEmptyArchive: true
                }
                failure {
                    echo 'CI Gateway failed - see archived report'
                }
            }
        }

        stage('Nightly Dashboard') {
            when {
                branch 'main'
            }
            steps {
                sh 'python scripts/cron_audit.py || true'
                sh 'python scripts/render_dashboard.py'
                archiveArtifacts artifacts: 'outputs/qa_r3/dashboard.html,outputs/qa_r3/history/**',
                                 fingerprint: true,
                                 allowEmptyArchive: true
            }
        }
    }

    post {
        always {
            junit testResults: 'outputs/qa_r3/ci_gate.json', allowEmptyResults: true
        }
    }
}
