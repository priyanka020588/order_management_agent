import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import hudson.model.ParametersDefinitionProperty
import hudson.model.StringParameterDefinition
import hudson.model.User
import hudson.model.Item
import hudson.plugins.git.BranchSpec
import hudson.plugins.git.GitSCM
import hudson.plugins.git.SubmoduleConfig
import hudson.plugins.git.UserRemoteConfig
import hudson.plugins.git.extensions.GitSCMExtension
import hudson.triggers.TimerTrigger
import hudson.util.Secret
import jenkins.branch.BranchSource
import jenkins.model.Jenkins
import jenkins.security.ApiTokenProperty
import org.jenkinsci.plugins.github.config.GitHubPluginConfig
import org.jenkinsci.plugins.github.config.HookSecretConfig
import org.jenkinsci.plugins.github_branch_source.BranchDiscoveryTrait
import org.jenkinsci.plugins.github_branch_source.GitHubSCMSource
import org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl
import org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.job.properties.PipelineTriggersJobProperty
import org.jenkinsci.plugins.workflow.multibranch.WorkflowMultiBranchProject

def jenkins = Jenkins.instance

def htmlPublisher = jenkins.pluginManager.getPlugin('htmlpublisher')
if (htmlPublisher == null) {
  println 'htmlpublisher plugin missing — Coverage Report will not appear until the Jenkins image is rebuilt with plugins.txt'
} else {
  println "htmlpublisher plugin present (${htmlPublisher.getVersion()}) — Coverage Report published on each build"
}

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

def stripTimerTriggers = { WorkflowJob job ->
  def prop = job.getProperty(PipelineTriggersJobProperty)
  if (prop != null) {
    def remaining = new ArrayList(prop.getTriggers().findAll { !(it instanceof TimerTrigger) })
    job.removeProperty(PipelineTriggersJobProperty)
    if (!remaining.isEmpty()) {
      job.addProperty(new PipelineTriggersJobProperty(remaining))
    }
  }
  job.save()
}

def mbMaster = jenkins.getItemByFullName("${mbName}/master")
if (mbMaster instanceof WorkflowJob) {
  stripTimerTriggers(mbMaster)
  println "Removed TimerTrigger from ${mbName}/master"
}

def cronSpec = '0 */4 * * *'
def scheduledName = 'order-agent-ci-master-scheduled'
def scheduled = jenkins.getItem(scheduledName)
if (scheduled == null) {
  scheduled = jenkins.createProject(WorkflowJob, scheduledName)
  println "Created job ${scheduledName}"
}

def credsId = store.getCredentials(domain).find { it.id == 'github-token' } != null ? 'github-token' : null
def repoUrl = 'https://github.com/priyanka020588/order_management_agent.git'
def scm = new GitSCM(
  [new UserRemoteConfig(repoUrl, '', '', credsId)],
  [new BranchSpec('*/master')],
  false,
  Collections.<SubmoduleConfig>emptyList(),
  null,
  null,
  Collections.<GitSCMExtension>emptyList()
)
def definition = new CpsScmFlowDefinition(scm, 'Jenkinsfile')
definition.setLightweight(true)
scheduled.setDefinition(definition)

scheduled.removeProperty(PipelineTriggersJobProperty)
scheduled.addProperty(new PipelineTriggersJobProperty([new TimerTrigger(cronSpec)]))

scheduled.removeProperty(ParametersDefinitionProperty)
scheduled.addProperty(new ParametersDefinitionProperty(
  new StringParameterDefinition('BRANCH_NAME', 'master', 'Fixed: this scheduled job always builds master')
))
scheduled.save()
println "Configured ${scheduledName} cron='${cronSpec}' branch=master Jenkinsfile"

jenkins.save()
