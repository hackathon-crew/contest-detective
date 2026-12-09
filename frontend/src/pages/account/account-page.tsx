import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, NavLink, useLocation, useNavigate, useParams } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { currentUserKey, useCurrentUser } from '@/entities/user'
import { AppearanceControl } from '@/features/appearance'
import { BillingOrdersPanel } from '@/features/billing'
import { apiClient } from '@/shared/api'
import { translateSystemText } from '@/shared/i18n'
import { SiteHeader } from '@/shared/ui/site-header'
import { Button, Toaster, toast } from '@huyanxius/ui'
import { User } from 'lucide-react'
import mark from '@/shared/assets/inkpaw-mark-56.webp'
import folder from '@/shared/assets/stickers/folder.png'
import { Ic, failure, NoticeContext, type NoticeAction } from './components'
import { accountTabs } from './contracts'
import { ProfilePanel } from './profile-panel'
import { PushPanel } from './push-panel'
import { FollowsPanel } from './follows-panel'
import { KeysPanel } from './keys-panel'
import { SettingsPanel } from './settings-panel'
import '@/features/auth/auth-controls.css'
import './account.css'
import { useLocale } from '@/shared/i18n/locale-context'

const panels = {
  profile: ProfilePanel,
  push: PushPanel,
  follows: FollowsPanel,
  keys: KeysPanel,
  billing: BillingOrdersPanel,
  settings: SettingsPanel,
}
const year = new Date().getFullYear()
const github = 'https://github.com/hackathon-crew/contest-detective'
const toastId = 'inkpaw-account-notice'
function Brand() {
  const { t } = useLocale()
  return (
    <Link className="brand" to="/" aria-label={t('Inkpaw 首页')}>
      <img className="px" src={mark} width={48} height={42} alt="" />
      <span className="wm">Inkpaw</span>
    </Link>
  )
}
const groups = [
  [
    '产品',
    [
      ['赛事库', '/contests'],
      ['问侦探', '/detective'],
      ['画像匹配', '/account/profile'],
      ['MCP 接入', '/#mcp'],
    ],
  ],
  [
    '资源',
    [
      ['使用说明', github + '#readme'],
      ['更新记录', github + '/releases'],
      ['问题反馈', github + '/issues'],
      ['参与开发', github + '/blob/main/CONTRIBUTING.md'],
    ],
  ],
  [
    '团队',
    [
      ['黑客松', 'https://github.com/hackathon-crew'],
      ['huyan', 'https://github.com/huyanxius'],
      ['SilasVista', 'https://github.com/xiaocheny214'],
    ],
  ],
  [
    '联系',
    [
      ['【团队邮箱】', ''],
      ['提交问题', github + '/issues/new'],
      ['GitHub 仓库', github],
    ],
  ],
] as const
export function AccountPage() {
  const { locale, t } = useLocale()
  const { data: user, isPending, error } = useCurrentUser(),
    { tab = 'profile' } = useParams(),
    location = useLocation(),
    navigate = useNavigate(),
    client = useQueryClient()
  const [loggingOut, setLoggingOut] = useState(false)
  useEffect(() => {
    const title = document.title
    document.title = t('个人中心 · Inkpaw')
    return () => {
      document.title = title
    }
  }, [t])
  const panel = useRef<HTMLDivElement>(null)
  function notify(text: string, action?: NoticeAction) {
    toast.custom(
      (id) => (
        <div className="toast">
          <Ic name="check" />
          <span>{translateSystemText(locale, text)}</span>
          {action && (
            <button
              className="linkbtn"
              type="button"
              onClick={() => {
                action.run()
                toast.dismiss(id)
              }}
            >
              {translateSystemText(locale, action.label)}
            </button>
          )}
        </div>
      ),
      { id: toastId, duration: action ? 5000 : 2600 },
    )
  }
  useEffect(
    () => () => {
      toast.dismiss(toastId)
    },
    [],
  )
  useEffect(() => {
    const el = panel.current
    if (!el) return
    el.classList.add('enter')
    const a = requestAnimationFrame(() => requestAnimationFrame(() => el.classList.remove('enter')))
    document
      .querySelector('.tab[aria-current="page"]')
      ?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
    return () => cancelAnimationFrame(a)
  }, [tab, user?.id])
  const summary = useQuery({
    queryKey: ['account-summary', user?.id],
    enabled: !!user,
    queryFn: ({ signal }) =>
      apiClient.request<{ follows: number; tracks: number }>('/account/summary', { signal }),
  })
  if (isPending)
    return (
      <div className="account-root">
        <main className="wrap head">
          <p>{t('正在读取账号…')}</p>
        </main>
      </div>
    )
  if (error)
    return (
      <div className="account-root">
        <main className="wrap head">
          <p role="alert">{translateSystemText(locale, failure(error))}</p>
        </main>
      </div>
    )
  if (!user) return <Navigate to="/login" replace state={{ returnTo: location }} />
  if (!(tab in panels)) return <Navigate to="/account/profile" replace />
  async function logout() {
    setLoggingOut(true)
    try {
      await apiClient.request('/auth/logout', { method: 'POST' })
      await client.cancelQueries()
      client.clear()
      client.setQueryData(currentUserKey, null)
      navigate('/')
    } catch (e) {
      notify(failure(e))
    } finally {
      setLoggingOut(false)
    }
  }
  return (
    <NoticeContext.Provider value={notify}>
      <div className="account-root">
        <SiteHeader
          utilities={
            <div className="flex items-center gap-2">
              <Link to="/account/profile" aria-label={t('个人中心')} className="auth-account-link">
                <span>{user.username}</span>
                <User aria-hidden="true" size={20} strokeWidth={1.75} />
              </Link>
              <Button variant="ghost" onClick={() => void logout()} disabled={loggingOut}>
                {t('退出')}
              </Button>
            </div>
          }
        />
        <main>
          <section className="wrap head">
            <h1>{t('个人中心')}</h1>
            <p className="head-lead">
              {user.username} ·{' '}
              {t('关注 {follows} 场 · 追踪 {tracks} 组条件', {
                follows: summary.data?.follows ?? '—',
                tracks: summary.data?.tracks ?? '—',
              })}
            </p>
          </section>
          <div className="wrap shell">
            <nav className="tabs" aria-label={t('个人中心')}>
              {accountTabs.map(([key, text, icon]) => (
                <NavLink className="tab" key={key} to={'/account/' + key}>
                  <Ic name={icon} />
                  {t(text)}
                  {key === 'follows' && !!summary.data?.follows && (
                    <span className="n">{summary.data.follows}</span>
                  )}
                </NavLink>
              ))}
            </nav>
            <div className="panel" ref={panel}>
              {accountTabs.map(([key]) => {
                const Panel = panels[key]
                return (
                  <div
                    key={key}
                    hidden={key !== 'profile' && tab !== key}
                    className={
                      key === 'profile' && tab !== key ? 'account-profile-inactive' : undefined
                    }
                  >
                    <Panel />
                  </div>
                )
              })}
            </div>
          </div>
        </main>
        <footer>
          <img
            className="stk px"
            src={folder}
            width={158}
            height={150}
            alt=""
            style={{ right: 'max(24px, calc((100vw - 1200px) / 2 + 24px))', top: -104 }}
          />
          <div className="wrap">
            <div className="foot">
              <div className="foot-brand">
                <Brand />
                <p>{t('帮大学生找比赛、核对截止时间的侦探。每条信息都附原文链接。')}</p>
              </div>
              {groups.map(([title, links]) => (
                <div className="foot-col" key={title}>
                  <h3>{t(title)}</h3>
                  <ul>
                    {links.map(([label, href]) => (
                      <li key={label}>
                        {href.startsWith('/') ? (
                          <Link to={href}>{translateSystemText(locale, label)}</Link>
                        ) : href ? (
                          <a
                            href={
                              locale === 'en' && label === '使用说明'
                                ? github + '/blob/main/README.en.md'
                                : href
                            }
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {translateSystemText(locale, label)}
                          </a>
                        ) : (
                          <span className="sel-all">{translateSystemText(locale, label)}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <div className="foot-bottom">
              <span>
                © {year} Inkpaw · {import.meta.env.VITE_BUILD_VERSION}
              </span>
              <span className="src">
                {t('赛事信息整理自 Devpost、HackerTrip、WaytoAGI 和主办方公众号')}
              </span>
              <AppearanceControl segmented />
            </div>
          </div>
        </footer>
        <Toaster
          className="account-toaster"
          position="bottom-center"
          visibleToasts={1}
          offset="calc(max(20px, env(safe-area-inset-bottom)) + var(--lift, 0px))"
          mobileOffset="calc(max(20px, env(safe-area-inset-bottom)) + var(--lift, 0px))"
        />
      </div>
    </NoticeContext.Provider>
  )
}
