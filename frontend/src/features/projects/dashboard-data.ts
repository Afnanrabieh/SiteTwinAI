import { demoProjects } from './projects'

export const currentUser = {
  name: 'Maya Levin',
  role: 'Project engineer',
  initials: 'ML',
}

export const featuredProjects = demoProjects.slice(0, 4)

export const dashboardStats = [
  { label: 'Total projects', value: '12', delta: '+2 this month', icon: 'projects' as const, tone: 'ink' as const },
  { label: 'Scans analyzed', value: '38', delta: '+8 this week', icon: 'scan' as const, tone: 'card' as const },
  { label: 'Deviations flagged', value: '70', delta: 'Across 8 projects', icon: 'deviation' as const, tone: 'signal' as const },
  { label: 'Avg. conformance', value: '97.9%', delta: '+1.2% vs. last month', icon: 'conformance' as const, tone: 'card' as const },
]

export const activityFeed = [
  { id: 'a1', actor: 'Maya Levin', action: 'completed an analysis', subject: 'North Tower Expansion', time: '12 min ago', tone: 'orange' },
  { id: 'a2', actor: 'Daniel Wu', action: 'uploaded an as-built scan', subject: 'Riverside Medical Center', time: '1 hour ago', tone: 'blue' },
  { id: 'a3', actor: 'Maya Levin', action: 'generated a report', subject: 'Harbor Point Residences', time: 'Yesterday, 4:32 PM', tone: 'green' },
  { id: 'a4', actor: 'A project alert', action: 'flagged a critical deviation', subject: 'North Tower Expansion · 42 mm', time: 'Yesterday, 2:10 PM', tone: 'red' },
]

export const notifications = [
  { id: 'n1', title: 'Critical deviation found', detail: 'Westfield Logistics Hub · 42 mm offset', time: '12 min ago' },
  { id: 'n2', title: 'Analysis complete', detail: 'North Tower Expansion · Level 07', time: '1 hour ago' },
]
