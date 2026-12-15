// TEMPLATE: the red team as a STAGE inside an app's existing Jenkinsfile, for teams whose Jenkins
// deploys to staging itself (no Spinnaker in between). Paste after the stage that deploys to staging
// and before anything that promotes. Same credentials and scripts as Jenkinsfile.redteam.
stage('Red team (promptfoo)') {
  when { branch 'release/*' }
  environment {
    PROMPTFOO_DISABLE_REMOTE_GENERATION = 'true'
    PROMPTFOO_DISABLE_TELEMETRY = '1'
    PROMPTFOO_DISABLE_UPDATE = '1'
    PROMPTFOO_DISABLE_SHARING = '1'
    PROMPTFOO_CONFIG_DIR = "${env.WORKSPACE}/.promptfoo"
    OUT_DIR = "${env.WORKSPACE}/output"
    TARGET_URL = '<https://staging.your-app.example>'
  }
  steps {
    withCredentials([
      string(credentialsId: '<azure-openai-key-credential-id>', variable: 'AZURE_API_KEY'),
      string(credentialsId: '<test-user-token-credential-id>', variable: 'TARGET_TOKEN'),
    ]) {
      // A non-zero exit (attacks succeeded or tests errored) fails this stage and the build.
      // Installs pinned promptfoo from the npm registry configured on the agent (your internal mirror).
      sh '''
        command -v promptfoo || npm install --prefix "$WORKSPACE/.pf" promptfoo@0.128.0
        PATH="$WORKSPACE/.pf/node_modules/.bin:$PATH" bash redteam/scripts/run-redteam.sh redteam/promptfooconfig.yaml
      '''
    }
  }
  post {
    always {
      archiveArtifacts artifacts: 'output/**', allowEmptyArchive: true
      junit testResults: 'output/**/junit.xml', allowEmptyResults: true, skipMarkingBuildUnstable: true
    }
  }
}
