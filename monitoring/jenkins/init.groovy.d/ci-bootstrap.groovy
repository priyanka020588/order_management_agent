import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import hudson.model.User
import hudson.model.Item
import hudson.util.Secret
import jenkins.branch.BranchSource
import jenkins.model.Jenkins
import jenkins.security.ApiTokenProperty
import org.jenkinsci.plugins.github.config.GitHubPluginConfig
import org.jenkinsci.plugins.github.config.HookSecretConfig
import org.jenkinsci.plugins.github_branch_source.BranchDiscoveryTrait
import org.jenkinsci.plugins.github_branch_source.GitHubSCMSource
import org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.multibranch.WorkflowMultiBranchProject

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

def old = jenkins.getItem('order-agent-ci')
if (old instanceof WorkflowJob && !old.isDisabled()) {
  old.setDisabled(true)
  old.save()
  println 'Disabled job order-agent-ci'
}

def mbName = 'order-agent-ci-multibranch'
if (jenkins.getItem(mbName) == null) {
  def mp = jenkins.createProject(WorkflowMultiBranchProject, mbName)
  def source = new GitHubSCMSource('priyanka020588', 'order_management_agent')
  def creds = store.getCredentials(domain).find { it.id == 'github-token' }
  if (creds != null) {
    source.setCredentialsId('github-token')
  }
  source.setTraits([new BranchDiscoveryTrait(3)])
  mp.getSourcesList().add(new BranchSource(source))
  mp.save()
  println "Created job ${mbName}"
}

jenkins.save()
