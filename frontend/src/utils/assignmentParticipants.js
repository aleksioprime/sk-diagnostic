export function assignmentParticipants(selected) {
  const person_ids = []
  const new_participants = []
  for (const person of selected) {
    if (person.registration_id) {
      const { registration_id, full_name } = person
      new_participants.push({ registration_id, full_name })
    } else {
      person_ids.push(person.person_id)
    }
  }
  return new_participants.length ? { person_ids, new_participants } : { person_ids }
}
