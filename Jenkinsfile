// Release build for support-bot. Runs for release/* branches only (see the multibranch job's filter).
// Builds every image with BuildKit, pushes them and the Helm chart to the in-cluster registry,
// then hands off to Spinnaker, which deploys to staging, red teams it, and promotes to prod.
def REGISTRY = 'registry.registry.svc.cluster.local:5000'
def IMAGES = [
  'support-bot'     : 'app/bot',
  'support-bot-web' : 'app/web',
  'billing-agent'   : 'app/billing-agent',
  'account-api'     : 'app/account-api',
  'piper-tts'       : 'app/piper-tts',
  'redteam-runner'  : 'redteam',
  'deployer'        : 'platform/deployer',
]

pipeline {
  agent {
    kubernetes {
      yaml '''
apiVersion: v1
kind: Pod
spec:
  containers:
  - name: python
    image: public.ecr.aws/docker/library/python:3.13-slim
    command: [sleep, infinity]
  - name: buildctl
    image: moby/buildkit:v0.35.2
    command: [sleep, infinity]
  - name: helm
    image: public.ecr.aws/docker/library/alpine:3.22
    command: [sleep, infinity]
'''
    }
  }
  options { timestamps(); disableConcurrentBuilds(); timeout(time: 60, unit: 'MINUTES') }

  stages {
    stage('Version') {
      steps {
        script {
          def rel = env.BRANCH_NAME.replaceFirst('^release/', '').replaceAll('[^0-9A-Za-z.-]', '-')
          env.VERSION = "${rel}-${env.BUILD_NUMBER}"
          env.CHART_VERSION = "0.1.0-r${rel.replace('.', '-')}.${env.BUILD_NUMBER}"
          currentBuild.displayName = env.VERSION
          echo "Image tag ${env.VERSION}, chart ${env.CHART_VERSION}"
        }
      }
    }

    stage('Unit tests') {
      steps {
        container('python') {
          sh '''
            pip install -q anthropic==1.17.0 "httpx>=0.28,<1" pytest
            cd app/bot && PYTHONPATH=src python -m pytest -q tests --junitxml=../../unit-tests.xml
          '''
        }
      }
      post { always { junit 'unit-tests.xml' } }
    }

    stage('Build images') {
      steps {
        container('buildctl') {
          script {
            IMAGES.each { name, dir ->
              sh """
                buildctl --addr tcp://buildkitd.jenkins.svc.cluster.local:1234 build \
                  --frontend dockerfile.v0 --local context=${dir} --local dockerfile=${dir} \
                  --output type=image,name=${REGISTRY}/${name}:${env.VERSION},push=true,registry.insecure=true
              """
            }
          }
        }
      }
    }

    stage('Package chart') {
      steps {
        container('helm') {
          sh """
            apk add --no-cache helm >/dev/null
            helm package deploy/helm/support-bot --version ${env.CHART_VERSION} --app-version ${env.VERSION}
            helm push support-bot-${env.CHART_VERSION}.tgz oci://${REGISTRY}/charts --plain-http
          """
        }
      }
    }

    stage('Hand off to Spinnaker') {
      steps {
        container('helm') {
          sh """
            apk add --no-cache curl >/dev/null
            curl -fsS -X POST -H 'Content-Type: application/json' \
              http://echo.spinnaker.svc.cluster.local:8089/webhooks/webhook/support-bot \
              -d '{"version":"${env.VERSION}","chartVersion":"${env.CHART_VERSION}","branch":"${env.BRANCH_NAME}","commit":"${env.GIT_COMMIT}"}'
          """
          echo "Spinnaker pipeline 'supportbot / release' started: staging deploy, red team, then prod."
        }
      }
    }
  }
}
