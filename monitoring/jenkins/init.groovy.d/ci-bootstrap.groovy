import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import hudson.model.User
import hudson.util.Secret
import jenkins.model.Jenkins
import jenkins.security.ApiTokenProperty
import org.jenkinsci.plugins.github.config.GitHubPluginConfig
import org.jenkinsci.plugins.github.config.HookSecretConfig
import org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl
import org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.job.properties.PipelineTriggersJobProperty
import hudson.plugins.git.BranchSpec
import hudson.plugins.git.GitSCM
import hudson.plugins.git.UserRemoteConfig
import com.cloudbees.jenkins.GitHubPushTrigger

def jenkins = Jenkins.instance
def secretsDir = new File(jenkins.rootDir, 'secrets')
secretsDir.mkdirs()

def tokenFile = new File(secretsDir, 'api-token.txt')
if (!tokenFile.exists()) {
  def user = User.getById('admin', false)
  if (user != null) {
    def prop = user.getProperty(ApiTokenProperty.class)
    def result = prop.tokenStore.generateNewToken('agent-sdk-ci')
    user.save()
    tokenFile.text = result.plainValue
  }
}

def webhookSecretFile = new File(secretsDir, 'github-webhook-secret.txt')
def webhookSecret
if (webhookSecretFile.exists()) {
  webhookSecret = webhookSecretFile.text.trim()
} else {
  webhookSecret = UUID.randomUUID().toString().replace('-', '')
  webhookSecretFile.text = webhookSecret
}

def store = SystemCredentialsProvider.instance.store
def domain = Domain.global()
def existing = store.getCredentials(domain).find { it.id == 'github-webhook-secret' }
if (existing == null) {
  store.addCredentials(domain, new StringCredentialsImpl(
    CredentialsScope.GLOBAL,
    'github-webhook-secret',
    'GitHub webhook shared secret for /github-webhook/',
    Secret.fromString(webhookSecret)
  ))
}

try {
  def gh = jenkins.getExtensionList(GitHubPluginConfig.class)[0]
  gh.hookSecretConfig = new HookSecretConfig('github-webhook-secret')
  gh.save()
} catch (Exception e) {
  println "GitHub hook secret not applied: ${e.message}"
}

def jobName = 'order-agent-ci'
if (jenkins.getItem(jobName) == null) {
  def repo = 'https://github.com/priyanka020588/order_management_agent.git'
  def scm = new GitSCM(
    [new UserRemoteConfig(repo, '', '', '')],
    [new BranchSpec('*/master')],
    false,
    [],
    null,
    null,
    []
  )
  def job = jenkins.createProject(WorkflowJob, jobName)
  def definition = new CpsScmFlowDefinition(scm, 'Jenkinsfile')
  definition.lightweight = true
  job.definition = definition
  job.addProperty(new PipelineTriggersJobProperty([new GitHubPushTrigger()]))
  job.save()
  println "Created job ${jobName}"
}

jenkins.save()
