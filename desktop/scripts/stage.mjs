// Gathers what the installer needs: the built pages, the frozen server (made by PyInstaller before this runs), and an
// optional personal question seed. The public build never includes a personal seed.
import { cpSync, existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const stage = path.join(here, '..', 'stage')
const web = path.join(here, '..', '..', 'web', 'out')

if (!existsSync(path.join(stage, 'backend', 'super-tutor-server'))) throw new Error('Run PyInstaller first: stage/backend/super-tutor-server is missing.')
if (!existsSync(path.join(web, 'index.html'))) throw new Error('Build the pages first: web/out is missing (cd web && npm run build).')

if (!existsSync(path.join(stage, 'legal', 'THIRD_PARTY_LICENSES.txt'))) throw new Error('Run python scripts/third_party_licenses.py first: installers must carry the license notices.')

rmSync(path.join(stage, 'webui'),{ recursive: true, force: true })
cpSync(web, path.join(stage, 'webui'), { recursive: true })

rmSync(path.join(stage, 'seed'), { recursive: true, force: true })
mkdirSync(path.join(stage, 'seed'), { recursive: true })
const personal = process.env.SUPERTUTOR_PERSONAL_SEED
if (personal) {
  if (!existsSync(path.join(personal, 'questions.jsonl'))) throw new Error(`No questions.jsonl in ${personal}`)
  cpSync(personal, path.join(stage, 'seed'), { recursive: true })
  console.log(`PERSONAL BUILD: question seed copied from ${personal}. Do not share this installer.`)
} else {
  writeFileSync(path.join(stage, 'seed', 'README.txt'), 'No personal seed in this build.\n')
  console.log('Public build: no personal seed.')
}
